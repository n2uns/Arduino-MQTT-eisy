#include "ISYarduino.h"
#include <WiFi.h>
#include <esp_system.h>
#include <math.h>
#include <string.h>
#include <ctype.h>

ISYarduino::ISYarduino(Client &network):mqtt(network) {}

static bool cleanText(const char *s,size_t limit,bool empty=false) {
  if (!s || strlen(s)>limit || (!empty && !*s)) return false;
  if (*s && (isspace((unsigned char)s[0]) || isspace((unsigned char)s[strlen(s)-1]))) return false;
  for (const unsigned char *p=(const unsigned char *)s;*p;++p) if (*p<32) return false;
  return true;
}
static bool identifier(const char *s) {
  if (!cleanText(s,32) || !isalpha((unsigned char)*s)) return false;
  for (const unsigned char *p=(const unsigned char *)s;*p;++p)
    if (*p>127 || !(isalnum(*p) || *p=='_')) return false;
  return (unsigned char)*s<128;
}
bool ISYarduino::add(const char *id,const char *label,const char *unit,bool binary,bool output,
                     const bool *df,bool *dr,const double *af,double *ar,double lo,double hi) {
  if (started || count>=MaxChannels || !identifier(id) || !cleanText(label,64)
      || !cleanText(unit,16,true) || !isfinite(lo) || !isfinite(hi) || lo>=hi
      || lo < -1000000 || hi > 1000000) return false;
  if (binary ? (!df || (output && !dr)) : (!af || (output && !ar))) return false;
  for (uint8_t i=0;i<count;i++) if (!strcmp(id,channels[i].id)) return false;
  Channel &c=channels[count++];
  strcpy(c.id,id); strcpy(c.label,label); strcpy(c.unit,unit);
  c.binary=binary;c.output=output;c.digitalFeedback=df;c.digitalRequest=dr;
  c.analogFeedback=af;c.analogRequest=ar;c.low=lo;c.high=hi;
  return true;
}
bool ISYarduino::addDigitalInput(const char *id,const char *label,const bool *f) {
  return add(id,label,"",true,false,f,nullptr,nullptr,nullptr,0,100);
}
bool ISYarduino::addDigitalOutput(const char *id,const char *label,bool *r,const bool *f) {
  return add(id,label,"",true,true,f,r,nullptr,nullptr,0,100);
}
bool ISYarduino::addAnalogInput(const char *id,const char *label,const double *f,const char *unit,double lo,double hi) {
  return add(id,label,unit,false,false,nullptr,nullptr,f,nullptr,lo,hi);
}
bool ISYarduino::addAnalogOutput(const char *id,const char *label,double *r,const double *f,const char *unit,double lo,double hi) {
  return add(id,label,unit,false,true,nullptr,nullptr,f,r,lo,hi);
}
bool ISYarduino::begin(const char *host,uint16_t port,const char *topic,const char *user,
                       const char *password,Debug debug) {
  if (started || !count || !port || !cleanText(host,253) || !cleanText(topic,120)
      || strchr(topic,'+') || strchr(topic,'#') || topic[strlen(topic)-1]=='/'
      || (password && *password && (!user || !*user))) return false;
  base=topic;hostName=host;brokerPort=port;userName=user?user:"";passwordText=password?password:"";
  requestTopic=base+"/v2/request";commandTopic=base+"/v2/command";
  capTopic=base+"/v2/capabilities";stateTopic=base+"/v2/state";
  level=debug;
  snprintf(session,sizeof(session),"%08lx%08lx%08lx%08lx",(unsigned long)esp_random(),
    (unsigned long)esp_random(),(unsigned long)esp_random(),(unsigned long)esp_random());
  snprintf(clientId,sizeof(clientId),"isy-%012llx-%08lx",(unsigned long long)ESP.getEfuseMac(),
           (unsigned long)esp_random());
  // Reserve only the bounded message buffer and a small command queue, no log storage.
  if (!mqtt.setBufferSize(8192)) return false;
  mutex=xSemaphoreCreateMutex(); queue=xQueueCreate(8,sizeof(Command));
  if (!mutex || !queue) {
    if (mutex) vSemaphoreDelete(mutex);
    if (queue) vQueueDelete(queue);
    mutex=nullptr;queue=nullptr;return false;
  }
  mqtt.setServer(hostName.c_str(),brokerPort);
  mqtt.setKeepAlive(15); mqtt.setSocketTimeout(2);
  mqtt.setCallback([this](char *t,byte *p,unsigned int n){receive(t,p,n);});
  started=true;
  if (xTaskCreate(worker,"isy-mqtt",8192,this,1,&task)!=pdPASS) {
    started=false;vSemaphoreDelete(mutex);vQueueDelete(queue);
    mutex=nullptr;queue=nullptr;return false;
  }
  log(Debug::Normal,"ISYarduino v2.0.0 started");
  return true;
}
void ISYarduino::poll() {
  if (!started || xSemaphoreTake(mutex,0)!=pdTRUE) return;
  Command cmd;
  // All application variable access happens here, never in the network task.
  while (xQueueReceive(queue,&cmd,0)==pdTRUE) {
    if (!online || !armed || cmd.epoch!=epoch || millis()-cmd.received>CommandExpiryMs) continue;
    Channel &c=channels[cmd.index];
    if (c.binary) *c.digitalRequest=cmd.value==100;
    else *c.analogRequest=cmd.value;
  }
  latest.valid=true;latest.sampled=millis();
  for (uint8_t i=0;i<count;i++) {
    Channel &c=channels[i];
    double v=c.binary?(*c.digitalFeedback?100:0):*c.analogFeedback;
    if (!isfinite(v) || v<c.low || v>c.high) latest.valid=false;
    latest.values[i]=v;
  }
  if (!latest.valid) {armed=false;xQueueReset(queue);}
  xSemaphoreGive(mutex);
}
bool ISYarduino::connected() const {
  if (!started || xSemaphoreTake(mutex,0)!=pdTRUE) return false;
  bool result=online && armed;
  xSemaphoreGive(mutex);return result;
}
void ISYarduino::worker(void *arg) {
  auto *self=static_cast<ISYarduino *>(arg);
  for (;;) {self->networkLoop();vTaskDelay(pdMS_TO_TICKS(20));}
}
void ISYarduino::setOffline() {
  xSemaphoreTake(mutex,portMAX_DELAY);
  if (online) log(Debug::Normal,"MQTT disconnected");
  online=false;armed=false;epoch++;xQueueReset(queue);
  xSemaphoreGive(mutex);
  lastValid=false;capabilitiesPending=true;forceFull=true;
}
void ISYarduino::networkLoop() {
  if (WiFi.status()!=WL_CONNECTED) {
    if (mqtt.connected()) mqtt.disconnect();
    setOffline();return;
  }
  if (!mqtt.connected()) {
    setOffline();
    uint32_t now=millis();
    if (lastTry && now-lastTry<RetryMs) return;
    lastTry=now;
    log(Debug::Normal,"Connecting MQTT");
    if (!mqtt.connect(clientId,userName.length()?userName.c_str():nullptr,
                      userName.length()?passwordText.c_str():nullptr)) {
      log(Debug::Normal,"MQTT connection failed");return;
    }
    if (!mqtt.subscribe(requestTopic.c_str(),0) || !mqtt.subscribe(commandTopic.c_str(),0)) {
      mqtt.disconnect();return;
    }
    xSemaphoreTake(mutex,portMAX_DELAY);online=true;armed=false;xSemaphoreGive(mutex);
    log(Debug::Normal,"MQTT connected");
  }
  if (!mqtt.loop()) {setOffline();return;}
  if (capabilitiesPending) {
    if (!capabilities()) return;
    capabilitiesPending=false;forceFull=true;
  }
  xSemaphoreTake(mutex,portMAX_DELAY);
  bool sampleCurrent=latest.valid && millis()-latest.sampled<2000;
  if (!sampleCurrent) {armed=false;xQueueReset(queue);}
  xSemaphoreGive(mutex);
  if (!sampleCurrent) {forceFull=true;return;}
  if (forceFull || millis()-lastReport>=ReportMs) {
    if (publishState(true)) {
      forceFull=false;lastReport=millis();
      xSemaphoreTake(mutex,portMAX_DELAY);armed=true;xSemaphoreGive(mutex);
    }
  } else publishState(false);
}
bool ISYarduino::capabilities() {
  JsonDocument doc;
  doc["version"]=2;doc["session"]=session;
  doc["firmware"]="2.0.0";
  JsonObject defs=doc["channels"].to<JsonObject>();
  for (uint8_t i=0;i<count;i++) {
    Channel &c=channels[i];
    JsonObject d=defs[c.id].to<JsonObject>();
    d["label"]=c.label;d["kind"]=c.binary?"binary":"number";d["direction"]=c.output?"output":"input";
    if (!c.binary) {d["unit"]=c.unit;d["min"]=c.low;d["max"]=c.high;}
  }
  String payload;serializeJson(doc,payload);
  if (payload.length()+capTopic.length()+16>=8192) {log(Debug::Normal,"Capabilities exceed MQTT buffer");return false;}
  bool sent=mqtt.publish(capTopic.c_str(),payload.c_str(),false);
  if (sent) log(Debug::Normal,"Capabilities published");
  return sent;
}
bool ISYarduino::publishState(bool full) {
  Sample copy;
  xSemaphoreTake(mutex,portMAX_DELAY);copy=latest;xSemaphoreGive(mutex);
  if (!copy.valid || millis()-copy.sampled>=2000) return false;
  JsonDocument doc;doc["version"]=2;doc["session"]=session;doc["seq"]=sequence+1;doc["full"]=full;
  JsonObject values=doc["values"].to<JsonObject>();
  bool changed=false;
  for (uint8_t i=0;i<count;i++) {
    Channel &c=channels[i];
    if (full || !lastValid || fabs(copy.values[i]-last[i])>=0.005) {
      values[c.id]=copy.values[i];changed=true;
    }
  }
  if (!changed) return true;
  String payload;serializeJson(doc,payload);
  if (payload.length()+stateTopic.length()+16>=8192 || !mqtt.publish(stateTopic.c_str(),payload.c_str(),false)) return false;
  sequence++;
  for (uint8_t i=0;i<count;i++) if (values.containsKey(channels[i].id)) {
    if (!lastValid || fabs(last[i]-copy.values[i])>=0.005) {
      char info[100];snprintf(info,sizeof(info),"Feedback %s = %.3f",channels[i].id,copy.values[i]);
      log(Debug::Verbose,info);
    }
    last[i]=copy.values[i];
  }
  lastValid=true;
  log(Debug::Verbose,full?"Full state published":"Changed state published");
  return true;
}
void ISYarduino::receive(char *topic,byte *payload,unsigned int length) {
  if (length>8192) return;
  JsonDocument doc;
  if (deserializeJson(doc,payload,length) || !doc["version"].is<int>() || doc["version"].as<int>()!=2) return;
  if (requestTopic==topic) {
    const char *request=doc["request"] | "";
    if (!strcmp(request,"capabilities_and_snapshot")) {
      xSemaphoreTake(mutex,portMAX_DELAY);armed=false;epoch++;xQueueReset(queue);xSemaphoreGive(mutex);
      capabilitiesPending=true;forceFull=true;
    }
    return;
  }
  if (commandTopic!=topic || strcmp(doc["session"] | "",session)) return;
  const char *id=doc["channel"] | "";
  if (!doc["value"].is<double>() || doc["value"].is<bool>()) return;
  double value=doc["value"].as<double>();
  for(uint8_t i=0;i<count;i++) {
    Channel &c=channels[i];
    if(strcmp(c.id,id)) continue;
    if(!c.output || !isfinite(value) || value<c.low || value>c.high ||
       (c.binary && value!=0 && value!=100)) return;
    xSemaphoreTake(mutex,portMAX_DELAY);
    if(online && armed) {
      Command cmd{i,value,epoch,millis()};
      if(xQueueSend(queue,&cmd,0)==pdTRUE) {
        char info[100];snprintf(info,sizeof(info),"Queued output %s = %.3f",id,value);
        log(Debug::Verbose,info);
      }
      else log(Debug::Normal,"Output request dropped: queue full");
    }
    xSemaphoreGive(mutex);
    return;
  }
}
void ISYarduino::log(Debug required,const char *message) {
  if ((uint8_t)level<(uint8_t)required) return;
  char line[128];
  int len=snprintf(line,sizeof(line),"[%lu] [ISY] %s\r\n",(unsigned long)millis(),message);
  if(len>0 && len<(int)sizeof(line) && Serial.availableForWrite()>=len)
    Serial.write((const uint8_t *)line,len); // bounded, no log history
}

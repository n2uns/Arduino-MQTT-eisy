#include <WiFi.h>
#include <ISYarduino.h>
#include "secrets.h"

// No GPIO outputs are driven in this first bench sketch.
// Each board needs a different DEVICE_TOPIC.
WiFiClient network;
ISYarduino isy(network);
double temperature = -2.5;
double setpointRequest = 20.0, setpointFeedback = 20.0;
bool simulatedInput = false;
bool relayRequest = false, relayFeedback = false;

void setup() {
  Serial.begin(115200);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
  bool ok = isy.addAnalogInput("temperature","Simulated Temperature",&temperature,"C",-40,125);
  ok &= isy.addDigitalInput("input_1","Simulated Input",&simulatedInput);
  ok &= isy.addDigitalOutput("relay_1","Simulated Relay",&relayRequest,&relayFeedback);
  ok &= isy.addAnalogOutput("setpoint","Simulated Setpoint",&setpointRequest,&setpointFeedback,"C",0,50);
  if (ok) ok = isy.begin(MQTT_HOST,MQTT_PORT,DEVICE_TOPIC,MQTT_USER,MQTT_PASSWORD,ISYarduino::Debug::Verbose);
  Serial.println(ok?"Bench firmware ready (no physical outputs)":"Configuration failed");
}
void loop() {
  isy.poll();
  // Only bench variables change. The real application must perform local checks
  // before driving any output, and report actual feedback, not the command.
  relayFeedback=relayRequest;
  setpointFeedback=setpointRequest;
  static uint32_t last=0;
  if(millis()-last>=5000) {
    last=millis();simulatedInput=!simulatedInput;
    temperature+=0.25;if(temperature>30) temperature=-2.5;
  }
  delay(10);
}

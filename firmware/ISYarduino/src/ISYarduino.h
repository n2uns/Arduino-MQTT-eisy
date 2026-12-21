#pragma once
#include <Arduino.h>
#include <Client.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/semphr.h>
#include <freertos/queue.h>

// The application owns all variables and handles physical output safety.
// Add channels before begin(), then call poll() in the application loop.
class ISYarduino {
public:
  enum class Debug : uint8_t { Off, Normal, Verbose };
  explicit ISYarduino(Client &network);
  bool addDigitalInput(const char *id,const char *label,const bool *feedback);
  bool addDigitalOutput(const char *id,const char *label,bool *requested,const bool *feedback);
  bool addAnalogInput(const char *id,const char *label,const double *feedback,
                      const char *unit,double low,double high);
  bool addAnalogOutput(const char *id,const char *label,double *requested,const double *feedback,
                       const char *unit,double low,double high);
  bool begin(const char *host,uint16_t port,const char *topic,const char *user=nullptr,
             const char *password=nullptr,Debug debug=Debug::Normal);
  void poll(); // nonblocking; samples feedback and handles queued requests
  bool connected() const;
private:
  static constexpr uint8_t MaxChannels=32;
  static constexpr uint32_t ReportMs=15000, RetryMs=5000, CommandExpiryMs=2000;
  struct Channel {
    char id[33],label[65],unit[17];
    bool binary,output;
    const bool *digitalFeedback;
    bool *digitalRequest;
    const double *analogFeedback;
    double *analogRequest;
    double low,high;
  };
  struct Sample { double values[MaxChannels]; bool valid; uint32_t sampled; };
  struct Command { uint8_t index; double value; uint32_t epoch,received; };
  Channel channels[MaxChannels]{};
  uint8_t count=0;
  PubSubClient mqtt;
  SemaphoreHandle_t mutex=nullptr;
  QueueHandle_t queue=nullptr;
  TaskHandle_t task=nullptr;
  Sample latest{};
  double last[MaxChannels]{};
  bool lastValid=false, started=false, online=false, armed=false;
  bool capabilitiesPending=true, forceFull=true;
  uint32_t epoch=0, sequence=0, lastReport=0, lastTry=0;
  Debug level=Debug::Normal;
  char session[33]{}, clientId[40]{};
  String base,hostName,userName,passwordText,requestTopic,commandTopic,capTopic,stateTopic;
  uint16_t brokerPort=1883;
  bool add(const char *,const char *,const char *,bool,bool,const bool *,bool *,
           const double *,double *,double,double);
  static void worker(void *);
  void networkLoop();
  void receive(char *,byte *,unsigned int);
  void setOffline();
  bool capabilities();
  bool publishState(bool);
  void log(Debug,const char *);
};

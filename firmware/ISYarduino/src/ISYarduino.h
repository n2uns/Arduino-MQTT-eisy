#pragma once
#include <Arduino.h>
#include <Client.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/semphr.h>
#include <freertos/queue.h>

/**
 * @brief Connects an ESP32 application to the Arduino-MQTT eisy plugin (protocol v2).
 *
 * Register application variables as channels in setup(), call begin() once,
 * and call poll() frequently in loop(). The application manages Wi-Fi;
 * this library runs MQTT in a separate FreeRTOS task.
 *
 * Inputs report measured values to eisy. Outputs have two separate variables:
 * a requested value (written by poll() when a valid remote command arrives)
 * and feedback (read by poll() to report the actual application state).
 * The library never reads or drives a GPIO directly. The application must
 * validate requests, enforce interlocks, apply its own safe-state policy, and
 * update feedback only after observing the result.
 *
 * Use one long-lived instance per board. The network Client and all registered
 * variable pointers must remain valid for the life of the sketch. Do not copy
 * or destroy an active instance; there is no stop/reconfigure API in v2.0.0.
 *
 * Channel registration rules (all add... methods):
 * - Register before begin(); up to 32 channels, also subject to message size.
 * - id: a unique, stable, case-sensitive ASCII identifier of 1–32 characters;
 *   starts with a letter and contains only letters, digits or underscores.
 * - label: nonempty display name of at most 64 bytes.
 * - unit: descriptive text of at most 16 bytes; an empty string is allowed.
 *   Text cannot have leading/trailing whitespace or ASCII control characters.
 * - Analog limits must be finite, low < high, and within ±1,000,000.
 *   Feedback outside the declared limits or not finite invalidates the entire
 *   current sample rather than silently clamping a reading.
 *
 * @note Serial diagnostics are optional and bounded; no log files are written.
 */
class ISYarduino {
public:
  /** @brief Serial diagnostic verbosity. Initialize Serial in your sketch. */
  enum class Debug : uint8_t {
    Off,     ///< No library diagnostic output.
    Normal,  ///< Startup, MQTT connection/reconnection, discovery and errors.
    Verbose  ///< Normal plus command queue and feedback/state publishing details.
  };

  /**
   * @brief Create a library instance using an application-owned network client.
   * @param network Long-lived Arduino Client, e.g. WiFiClient for bench MQTT
   *                or a properly configured WiFiClientSecure for TLS.
   *
   * The client must remain valid. The constructor does not connect to Wi-Fi
   * or the MQTT broker; begin() starts networking.
   */
  explicit ISYarduino(Client &network);

  /**
   * @brief Register a read-only digital input, such as a switch or alarm.
   * @param id Unique stable channel identifier (see class rules).
   * @param label Display name in eisy.
   * @param feedback Pointer to an application-owned bool containing actual state.
   *                 false is reported as 0; true as 100.
   * @return true if registered; false for invalid arguments, duplicate ID,
   *         full channel table, or registration attempted after begin().
   * @note Update the variable yourself; the library does not sample a GPIO.
   */
  bool addDigitalInput(const char *id,const char *label,const bool *feedback);

  /**
   * @brief Register a remotely requested digital output, such as a relay.
   * @param id Unique stable channel identifier.
   * @param label Display name in eisy.
   * @param requested Pointer to a writable bool. poll() writes false/true
   *                  for accepted MQTT commands with wire values 0/100.
   * @param feedback Pointer to a separate bool indicating actual output state.
   *                 This, not requested, is reported back to eisy.
   * @return true if registered; false if registration fails (see class rules).
   * @warning Initialize both variables to safe states. Your application decides
   *          whether to act on a request; disconnect does not reset either value.
   */
  bool addDigitalOutput(const char *id,const char *label,bool *requested,const bool *feedback);

  /**
   * @brief Register a read-only analog measurement in engineering units.
   * @param id Unique stable channel identifier.
   * @param label Display name in eisy.
   * @param feedback Pointer to an application-owned double (actual reading).
   * @param unit Descriptive unit, e.g. "C", "V", "A" or "" for unitless data.
   * @param low Inclusive minimum valid reading.
   * @param high Inclusive maximum valid reading; must be greater than low.
   * @return true if registered; false if registration fails (see class rules).
   * @note Pass the actual value, not a value multiplied by 100. Negative and
   *       fractional values are supported. Unit text does not select an IoX UOM.
   */
  bool addAnalogInput(const char *id,const char *label,const double *feedback,
                      const char *unit,double low,double high);

  /**
   * @brief Register a remotely requested numeric output, such as a setpoint.
   * @param id Unique stable channel identifier.
   * @param label Display name in eisy.
   * @param requested Pointer to a writable double for accepted commands.
   * @param feedback Pointer to a separate double storing the actual applied value.
   * @param unit Descriptive engineering unit, or "" for unitless data.
   * @param low Inclusive minimum valid request and feedback.
   * @param high Inclusive maximum valid request and feedback; greater than low.
   * @return true if registered; false if registration fails (see class rules).
   * @note Requests outside the range are rejected, not clamped. Application
   *       interlocks, slew limits, and physical actuation remain your responsibility.
   */
  bool addAnalogOutput(const char *id,const char *label,double *requested,const double *feedback,
                       const char *unit,double low,double high);

  /**
   * @brief Start MQTT networking after registering at least one channel.
   * @param host MQTT broker hostname or IP address (1–253 bytes).
   * @param port Broker TCP port (nonzero; e.g. 1883 or your assigned port).
   * @param topic Unique device base topic, e.g. "bench/esp32-a" (1–120 bytes,
   *              no '+' or '#' wildcards and no trailing slash).
   *              Must match the eisy plugin's protocol-v2 device topic.
   * @param user Optional MQTT username; nullptr or "" for anonymous access.
   * @param password Optional MQTT password; nonempty only with a username.
   * @param debug Optional serial diagnostic level; default Debug::Normal.
   * @return true if configuration is accepted and the worker task starts;
   *         false if arguments/resources are invalid, no channels are registered,
   *         or the instance was already started. true does not mean MQTT is online.
   *
   * Start/manage Wi-Fi separately. This method returns before broker connection;
   * the worker retries automatically while Wi-Fi is connected. Broker and topic
   * strings are copied into the instance. Keep credentials outside shared source.
   * Transport security depends on the supplied Client; MQTT port selection does
   * not enable TLS automatically.
   */
  bool begin(const char *host,uint16_t port,const char *topic,const char *user=nullptr,
             const char *password=nullptr,Debug debug=Debug::Normal);

  /**
   * @brief Service application variables without blocking on network I/O.
   *
   * Call often from loop() (e.g. every 10 ms in the bench example). Reads
   * feedback for every channel and delivers queued, valid output requests.
   * May skip an iteration if the internal mutex is busy. Keep the application
   * responsive: feedback older than 2 seconds disarms command handling,
   * and queued requests older than 2 seconds are discarded.
   *
   * The worker publishes changed feedback and full snapshots about every
   * 15 seconds when a valid current sample and broker connection are available.
   * Access registered variables from the same application task as poll(), or
   * synchronize any other task accessing them yourself.
   */
  void poll(); // nonblocking; samples feedback and handles queued requests

  /**
   * @brief Check whether MQTT is online and the local command path is armed.
   * @return true when the library has a connection and has successfully
   *         published a full valid snapshot; false before readiness, after
   *         loss of connectivity or valid feedback, or if the mutex is busy.
   * @note Does not prove that eisy received the snapshot or that its plugin is
   *       running, and is not a safety interlock.
   */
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

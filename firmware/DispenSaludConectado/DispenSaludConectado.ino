#include <Arduino.h>
#include <ArduinoJson.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <WebServer.h>
#include <Preferences.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <esp_sntp.h>
#include <esp_partition.h>
#include <atomic>
#include "Storage.h"
#include "ServerCA.h"
#include "StableInput.h"
#include "RemoteControl.h"
#include "HardwareLog.h"

// ESP32 classic, pin map supplied by the circuit's author. No motor control.
constexpr uint8_t SENSOR_PINS[4] = {16,17,18,19};
constexpr uint8_t BUTTON_PINS[4] = {15,4,23,5};
constexpr uint8_t LED_PINS[4] = {25,26,27,14};
constexpr uint8_t BUZZER_PIN = 33;
constexpr char API_BASE[] = "https://www.dispensalud.site/api/devices/v1/";
constexpr uint32_t ALERT_MS = 60000, LATE_MS = 86400000;
LiquidCrystal_I2C lcd(0x27,16,2);
WebServer portal(80);
Preferences preferences;
StableInput sensors[4] = {StableInput(200),StableInput(200),StableInput(200),StableInput(200)};
StableInput buttons[4] = {StableInput(40),StableInput(40),StableInput(40),StableInput(40)};
struct Config { String ssid, password, deviceId, secret, apPassword; bool activeLow[4]; };
Config cfg;
SemaphoreHandle_t configLock;
QueueHandle_t plans, jobs, answers;
QueueHandle_t controlReports,controlResponses;
std::atomic<bool> controlWanted(false),controlUrgent(false),resetControl(false);
RemoteControl remoteControl;
bool reportedLeds[4]={},reminderActive[4]={},testModeReported=false;
char activeOccurrenceIds[4][65]={};
bool reminderSilenced[4]={},audibleSlots[4]={},buzzerActive=false,buzzerOutput=false;
OutputOrigin buzzerOrigin=ORIGIN_IDLE;
OutputOrigin reportedOrigins[4]={};
struct CommandAck { char id[33];uint64_t sequence;ControlResult result; };
CommandAck controlAcks[8]={};uint8_t controlAckCount=0;
struct SendJob { uint32_t index; EventRecord event; };
struct SendAnswer { uint32_t index; bool accepted; int status; };
std::atomic<bool> clockTrusted(false), reconnectRequested(false);
std::atomic<int> lastHttp(0);
char bootId[17];
bool portalOpen=false, buttonDown[4]={}, armed[4]={}, initialPlan=false;
uint32_t portalSince=0, portalCloseAt=0, heldSince=0, quietSince[4]={}, startedAt[4]={}, lastScreen=0;
char candidateId[4][65]={};

const char *originName(OutputOrigin origin) {
  const char *names[]={"IDLE","REMINDER","REMOTE","TEST","BUTTON_TEST","SAFETY"};return names[origin];
}
const char *hardwareName(HardwareKind kind) {
  const char *names[]={"BUTTON_PRESSED","SENSOR_CHANGED","LED_CHANGED","MODE_CHANGED","HARDWARE_ERROR","BUZZER_CHANGED","REMINDER_SILENCED"};return names[kind];
}
const char *resultName(ControlResult result) {
  const char *names[]={"OK","REMINDER_ACTIVE","EXPIRED","STALE_SEQUENCE","STORAGE_ERROR","INVALID_COMMAND","CLOCK_UNTRUSTED","TEST_MODE_ACTIVE","NO_ACTIVE_REMINDER","REMINDER_CHANGED"};return names[result];
}
void recordHardware(HardwareKind kind,uint8_t slot,bool value,OutputOrigin origin) {
  HardwareRecord event={};strlcpy(event.bootId,bootId,sizeof(event.bootId));
  event.sequence=++hardwareSequence;event.uptime=millis();event.observedAt=epochMs();
  event.kind=kind;event.slot=slot;event.value=value;event.origin=origin;
  appendHardware(event);
}
void outputLed(uint8_t index,bool on,OutputOrigin origin) {
  digitalWrite(LED_PINS[index],on?HIGH:LOW);reportedOrigins[index]=origin;
  if(reportedLeds[index]!=on){reportedLeds[index]=on;recordHardware(HW_LED,index+1,on,origin);}
}
void trackTestMode(OutputOrigin origin) {
  bool active=remoteControl.testing(millis());
  if(active!=testModeReported){testModeReported=active;recordHardware(HW_MODE,0,active,origin);}
}
void clearRemoteOutputs() {
  remoteControl.reset();controlAckCount=0;trackTestMode(ORIGIN_SAFETY);
}
String hardwareId(const HardwareRecord &event) { return String(event.bootId)+"-"+String(event.sequence); }
void makeControlReport() {
  JsonDocument doc;auto state=doc["state"].to<JsonObject>();
  bool low[4];xSemaphoreTake(configLock,portMAX_DELAY);for(uint8_t i=0;i<4;i++)low[i]=cfg.activeLow[i];xSemaphoreGive(configLock);
  for(uint8_t i=0;i<4;i++) {
    state["leds"][i]=reportedLeds[i];state["reminderActive"][i]=reminderActive[i];state["ledOrigins"][i]=originName(reportedOrigins[i]);
    if(activeOccurrenceIds[i][0])state["activeOccurrences"][i]=activeOccurrenceIds[i];else state["activeOccurrences"][i]=nullptr;
    state["reminderSilenced"][i]=reminderSilenced[i];
    if(sensors[i].ready())state["sensors"][i]=sensors[i].value()!=low[i];else state["sensors"][i]=nullptr;
    if(buttons[i].ready())state["buttons"][i]=buttons[i].value();else state["buttons"][i]=nullptr;
  }
  auto sound=state["buzzer"].to<JsonObject>();
  sound["active"]=buzzerActive;sound["output"]=buzzerOutput;sound["source"]=originName(buzzerOrigin);
  for(uint8_t i=0;i<4;i++)sound["activeSlots"][i]=audibleSlots[i];
  if(remoteControl.buzzerTesting(millis())&&epochMs())sound["testUntil"]=epochMs()+remoteControl.buzzerRemaining(millis());else sound["testUntil"]=nullptr;
  if(remoteControl.testing(millis())&&epochMs())state["testModeUntil"]=epochMs()+remoteControl.remaining(millis());else state["testModeUntil"]=nullptr;
  if(!hardwareHealthy)state["telemetryError"]="HARDWARE_STORAGE_ERROR";
  else if(hardwareFull)state["telemetryError"]="HARDWARE_LOG_FULL";else state["telemetryError"]=nullptr;
  auto acks=doc["acks"].to<JsonArray>();
  for(uint8_t i=0;i<controlAckCount;i++) {
    auto ack=acks.add<JsonObject>();ack["id"]=controlAcks[i].id;ack["sequence"]=controlAcks[i].sequence;
    ack["status"]=controlAcks[i].result==RESULT_OK?"executed":controlAcks[i].result==RESULT_EXPIRED?"expired":"error";
    ack["code"]=resultName(controlAcks[i].result);
  }
  auto events=doc["hardwareEvents"].to<JsonArray>();
  for(uint32_t index=hardwareAck;hardwareHealthy&&index<hardwareCount&&index<hardwareAck+12;index++) {
    HardwareRecord event;if(!readHardware(index,event)){hardwareHealthy=false;break;}
    auto row=events.add<JsonObject>();row["id"]=hardwareId(event);row["bootId"]=event.bootId;row["sequence"]=event.sequence;
    row["kind"]=hardwareName(event.kind);row["slot"]=event.slot;row["value"]=event.value;row["source"]=originName(event.origin);
    if(event.observedAt)row["observedAt"]=event.observedAt;else row["observedAt"]=nullptr;row["uptimeMs"]=event.uptime;
  }
  String *text=new(std::nothrow) String;
  if(!text)return;serializeJson(doc,*text);
  if(xQueueSend(controlReports,&text,0)!=pdTRUE)delete text;
}
bool commandIdentity(JsonObject row) {
  String id=row["id"].as<String>();if(id.length()!=32||!row["sequence"].is<uint64_t>()||!row["sequence"].as<uint64_t>())return false;
  for(char c:id)if(!isDigit(c)&&(c<'a'||c>'f'))return false;return true;
}
void applyControlResponse(const String &response) {
  JsonDocument doc;
  if(deserializeJson(doc,response)||doc["schema"]!=2||!doc["commands"].is<JsonArray>()||doc["commands"].size()>8)return;
  uint64_t floor=doc["sequenceFloor"]|uint64_t(0);
  if(floor>remoteControl.highest){if(preferences.putULong64("controlSeq",floor)!=8)return;remoteControl.floor(floor);}
  for(JsonVariant id:doc["acknowledgedCommandIds"].as<JsonArray>()) {
    for(uint8_t i=0;i<controlAckCount;)if(id.as<String>()==controlAcks[i].id){for(uint8_t j=i+1;j<controlAckCount;j++)controlAcks[j-1]=controlAcks[j];controlAckCount--;}else i++;
  }
  uint32_t accepted=hardwareAck;
  for(JsonVariant id:doc["acceptedHardwareIds"].as<JsonArray>()) {
    HardwareRecord event;
    if(accepted<hardwareCount&&readHardware(accepted,event)&&id.as<String>()==hardwareId(event))accepted++;
  }
  if(accepted>hardwareAck)saveHardwareAck(preferences,accepted);
  for(JsonObject row:doc["commands"].as<JsonArray>()) {
    if(!commandIdentity(row)||controlAckCount>=8)continue;
    const String id=row["id"].as<String>();bool pending=false;
    for(uint8_t i=0;i<controlAckCount;i++)pending|=id==controlAcks[i].id;
    if(pending)continue;
    RemoteCommand command={};command.sequence=row["sequence"].as<uint64_t>();command.expiresAt=row["expiresAt"]|int64_t(0);
    String action=row["action"].as<String>();
    bool valid=row["expiresAt"].is<int64_t>()&&command.sequence<=9007199254740991ULL;
    if(action=="SET_LED")command.action=SET_LED_COMMAND;
    else if(action=="GET_STATUS")command.action=STATUS_COMMAND;
    else if(action=="LED_TEST")command.action=LED_TEST_COMMAND;
    else if(action=="TEST_MODE")command.action=TEST_MODE_COMMAND;
    else if(action=="SILENCE_REMINDER")command.action=SILENCE_COMMAND;
    else if(action=="BUZZER_TEST")command.action=BUZZER_TEST_COMMAND;else valid=false;
    command.slot=row["slot"]|0;command.on=row["parameters"]["on"]|false;command.enabled=row["parameters"]["enabled"]|false;
    command.duration=row["parameters"]["durationMs"]|uint32_t(0);
    if(command.action==SET_LED_COMMAND)valid&=row["slot"].is<uint8_t>()&&row["parameters"]["on"].is<bool>()&&row["parameters"]["durationMs"].is<uint32_t>();
    if(command.action==LED_TEST_COMMAND||command.action==TEST_MODE_COMMAND)valid&=row["parameters"]["durationMs"].is<uint32_t>();
    if(command.action==TEST_MODE_COMMAND)valid&=row["parameters"]["enabled"].is<bool>();
    if(command.action==BUZZER_TEST_COMMAND)valid&=row["parameters"]["durationMs"].is<uint32_t>();
    if(command.action==SILENCE_COMMAND){
      valid&=row["slot"].is<uint8_t>()&&row["parameters"]["occurrenceId"].is<const char*>();
      String occurrence=row["parameters"]["occurrenceId"]|"";valid&=occurrence.length()==64;
      strlcpy(command.occurrenceId,occurrence.c_str(),sizeof(command.occurrenceId));
    }
    ControlResult result=valid?remoteControl.check(command,reminderActive,millis(),epochMs()):RESULT_INVALID;
    if(result!=RESULT_STALE) {
      if(!storageHealthy||preferences.putULong64("controlSeq",command.sequence)!=8)result=RESULT_STORAGE;
      else {
        remoteControl.floor(command.sequence);
        if(result==RESULT_OK&&command.action==SILENCE_COMMAND)result=silenceCurrentReminder(command);
        if(result==RESULT_OK)remoteControl.apply(command,millis(),epochMs());
      }
    }
    auto &ack=controlAcks[controlAckCount++];strlcpy(ack.id,id.c_str(),sizeof(ack.id));ack.sequence=command.sequence;ack.result=result;
    trackTestMode(ORIGIN_REMOTE);controlUrgent.store(true);
  }
}

const char *kindName(uint8_t kind) {
  switch(kind){case ALERT:return "ALERT";case SILENCED:return "SILENCED";case ACCESS:return "ACCESS";default:return "MISSED";}
}
int64_t epochMs() { return clockTrusted.load() ? int64_t(time(nullptr))*1000 : 0; }
String eventId(const EventRecord &event) {return String(event.occurrenceId)+"-"+kindName(event.kind);}
bool validId(const String &id) {
  if(id.length()!=64)return false;
  for(char c:id)if(!isDigit(c)&&(c<'a'||c>'f'))return false;
  return true;
}
void loadConfig() {
  preferences.begin("dispensalud",false);
  JsonDocument saved;
  deserializeJson(saved,preferences.getString("config","{}"));
  cfg.ssid=saved["ssid"]|"";
  cfg.password=saved["password"]|"";
  cfg.deviceId=saved["deviceId"]|"";
  cfg.secret=saved["secret"]|"";
  cfg.apPassword=preferences.getString("apKey");
  if(cfg.apPassword.length()!=12){
    cfg.apPassword="";
    for(uint8_t i=0;i<12;i++)cfg.apPassword+="ABCDEFGHJKLMNPQRSTUVWXYZ23456789"[esp_random()%32];
    preferences.putString("apKey",cfg.apPassword);
  }
  for(uint8_t i=0;i<4;i++)cfg.activeLow[i]=saved["activeLow"][i]|true;
}
String escape(const String &value) {
  String text=value;text.replace("&","&amp;");text.replace("<","&lt;");text.replace(">","&gt;");
  text.replace("\"","&quot;");text.replace("'","&#39;");return text;
}
String portalNonce;
void openPortal() {
  if(portalOpen)return;
  xSemaphoreTake(configLock,portMAX_DELAY);String password=cfg.apPassword;xSemaphoreGive(configLock);
  WiFi.mode(WIFI_AP_STA);
  WiFi.softAP(("DispenSalud-"+String(bootId).substring(12)).c_str(),password.c_str());
  portalNonce=String(esp_random(),HEX)+String(esp_random(),HEX);
  portalOpen=true;portalSince=millis();
  portal.begin();
  Serial.println("Configuracion local: conectar a la red DispenSalud y abrir http://192.168.4.1");
  // AP password is shown only on the physical LCD, never in remote telemetry.
}
void setupPortal() {
  portal.on("/",HTTP_GET,[]{
    if(portal.client().localIP()!=WiFi.softAPIP()){portal.send(403);return;}
    String page=R"HTML(<!doctype html><html lang="es"><meta name="viewport" content="width=device-width,initial-scale=1">
      <title>Configurar DispenSalud</title><style>body{font:18px system-ui;max-width:560px;margin:24px auto;padding:16px;color:#103c52}input,button{box-sizing:border-box;width:100%;padding:14px;margin:8px 0}button{background:#087dab;color:white;border:0;border-radius:12px}</style>
      <h1>Conecta tu pastillero</h1><p>Usa una red de 2.4 GHz. Esta pantalla solo aparece cerca del equipo.</p>
      <button onclick="buscar()">Buscar redes</button><div id="redes"></div>
      <form method="post" action="/save"><input type="hidden" name="nonce" value=")HTML";
    page+=portalNonce;
    page+=R"HTML("><label>Nombre de la red<input id="ssid" name="ssid" maxlength="32" required></label>
      <label>Contraseña del Wi-Fi<input type="password" name="password" maxlength="63" autocomplete="new-password"></label>
      <label>ID del equipo (desde Mi pastillero)<input name="deviceId" minlength="24" maxlength="24" required></label>
      <label>Clave privada del equipo<input type="password" name="secret" minlength="30" maxlength="128" required autocomplete="off"></label>
      <p>La configuración del sensor normalmente es activo en LOW.</p>)HTML";
    for(uint8_t i=0;i<4;i++)page+="<label>Casilla "+String(i+1)+" <select name='low"+String(i)+"'><option value='1'>Activo LOW</option><option value='0'>Activo HIGH</option></select></label><br>";
    page+=R"HTML(<button>Guardar y conectar</button></form>
      <script>async function buscar(){const r=await fetch('/networks');const d=await r.json();const e=document.querySelector('#redes');e.replaceChildren();if(d.busy){e.textContent='Buscando. Pulsa de nuevo en unos segundos.';return;}for(const n of d.networks){const b=document.createElement('button');b.textContent=n;b.onclick=()=>{document.querySelector('#ssid').value=n};e.append(b)}}</script></html>)HTML";
    portal.sendHeader("Cache-Control","no-store");portal.send(200,"text/html; charset=utf-8",page);
  });
  portal.on("/networks",HTTP_GET,[]{
    if(portal.client().localIP()!=WiFi.softAPIP()){portal.send(403);return;}
    JsonDocument doc;auto networks=doc["networks"].to<JsonArray>();
    int n=WiFi.scanComplete();
    if(n==WIFI_SCAN_FAILED){WiFi.scanNetworks(true);doc["busy"]=true;}
    else if(n==WIFI_SCAN_RUNNING)doc["busy"]=true;
    else {for(int i=0;i<n&&i<20;i++)networks.add(WiFi.SSID(i));WiFi.scanDelete();}
    String response;serializeJson(doc,response);portal.send(200,"application/json",response);
  });
  portal.on("/save",HTTP_POST,[]{
    if(portal.client().localIP()!=WiFi.softAPIP()){portal.send(403);return;}
    String id=portal.arg("deviceId"),secret=portal.arg("secret"),ssid=portal.arg("ssid"),password=portal.arg("password");
    bool hex=id.length()==24;for(char c:id)hex&=isDigit(c)||(c>='a'&&c<='f');
    if(portal.arg("nonce")!=portalNonce||!hex||secret.length()<30||secret.length()>128||ssid.isEmpty()||ssid.length()>32||password.length()>63){
      portal.send(400,"text/plain; charset=utf-8","Revisa los datos y vuelve a abrir la pantalla.");return;
    }
    xSemaphoreTake(configLock,portMAX_DELAY);
    // Avoid mixing histories when moving the physical unit to another device identity.
    if(!cfg.deviceId.isEmpty() && cfg.deviceId!=id && (disk.ledgerCount||remoteControl.highest||hardwareCount)){
      xSemaphoreGive(configLock);
      portal.send(409,"text/plain; charset=utf-8","Este equipo tiene historial. Conserva su ID o solicita un reinicio controlado.");return;
    }
    JsonDocument saved;
    saved["ssid"]=ssid;saved["password"]=password;saved["deviceId"]=id;saved["secret"]=secret;
    for(uint8_t i=0;i<4;i++)saved["activeLow"][i]=portal.arg("low"+String(i))!="0";
    String encoded;serializeJson(saved,encoded);
    // One atomic NVS value prevents partial SSID/device-key updates after power loss.
    bool ok=preferences.putString("config",encoded)==encoded.length();
    if(ok){
      cfg.ssid=ssid;cfg.password=password;cfg.deviceId=id;cfg.secret=secret;
      for(uint8_t i=0;i<4;i++)cfg.activeLow[i]=saved["activeLow"][i];
    }
    xSemaphoreGive(configLock);
    if(!ok){portal.send(507,"text/plain","No se pudo guardar. No desconectes el equipo.");return;}
    reconnectRequested.store(true);
    portalCloseAt=millis()+2500;
    portal.send(200,"text/html; charset=utf-8","<h1>Configuración guardada</h1><p>El equipo intentará conectarse. Vuelve a tu red habitual y revisa Mi pastillero.</p>");
  });
}

class LimitedResponse : public Stream {
 public:
  String text;bool overflow=false;
  size_t write(uint8_t c) override {return write(&c,1);}
  size_t write(const uint8_t *data,size_t size) override {
    if(text.length()+size>65536||!text.concat(reinterpret_cast<const char*>(data),size)){overflow=true;return 0;}
    return size;
  }
  int available() override{return 0;} int read() override{return -1;} int peek() override{return -1;}
  void flush() override{}
};
int https(const Config &config,const String &path,const String *payload,String &response) {
  WiFiClientSecure secure;secure.setCACert(SERVER_CA);secure.setHandshakeTimeout(6);
  HTTPClient http;http.setConnectTimeout(4000);http.setTimeout(6000);
  http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
  if(!http.begin(secure,String(API_BASE)+config.deviceId+"/"+path))return -1;
  http.addHeader("Authorization","Bearer "+config.secret);
  int status;
  if(payload){http.addHeader("Content-Type","application/json");status=http.POST(*payload);}
  else status=http.GET();
  if(status>0){
    LimitedResponse output;
    int bytes=http.writeToStream(&output);
    if(bytes<0||output.overflow)status=-2;else response=std::move(output.text);
  }
  http.end();return status;
}
void networkTask(void *) {
  uint32_t reconnectAt=0,planAt=0,retryAt=0,controlAt=0,reportSequence=0;
  uint8_t controlFailures=0;bool ntpStarted=false,wasConnected=false,waitingReport=false,newControlSession=true;
  char sessionId[17]={};
  for(;;){
    Config config;xSemaphoreTake(configLock,portMAX_DELAY);config=cfg;xSemaphoreGive(configLock);
    uint32_t now=millis();
    if(reconnectRequested.exchange(false)){WiFi.disconnect();reconnectAt=0;planAt=0;newControlSession=true;resetControl.store(true);}
    if(WiFi.status()!=WL_CONNECTED){
      if(wasConnected){wasConnected=false;newControlSession=true;waitingReport=false;resetControl.store(true);}
      if(!config.ssid.isEmpty()&&int32_t(now-reconnectAt)>=0){
        WiFi.begin(config.ssid.c_str(),config.password.c_str());reconnectAt=now+30000;
      }
      vTaskDelay(pdMS_TO_TICKS(200));continue;
    }
    if(!wasConnected){wasConnected=true;newControlSession=true;controlAt=0;}
    if(!ntpStarted){
      sntp_set_time_sync_notification_cb([](struct timeval*){clockTrusted.store(true);});
      configTzTime("PET5","time.google.com","pool.ntp.org");ntpStarted=true;
    }
    if(!clockTrusted.load()||config.deviceId.isEmpty()||config.secret.isEmpty()){
      vTaskDelay(pdMS_TO_TICKS(200));continue;
    }
    if(newControlSession) {
      snprintf(sessionId,sizeof(sessionId),"%08lx%08lx",(unsigned long)esp_random(),(unsigned long)esp_random());
      reportSequence=0;newControlSession=false;waitingReport=false;
      String *old=nullptr;while(xQueueReceive(controlReports,&old,0)==pdTRUE)delete old;
      resetControl.store(true);
    }
    if(controlUrgent.exchange(false)&&int32_t(now-controlAt)<0)controlAt=now+1000;
    if(int32_t(now-controlAt)>=0&&!waitingReport){controlWanted.store(true);waitingReport=true;}
    String *report=nullptr;
    if(waitingReport&&xQueueReceive(controlReports,&report,0)==pdTRUE) {
      JsonDocument doc;bool valid=!deserializeJson(doc,*report);delete report;waitingReport=false;
      if(valid) {
        doc["protocol"]=2;doc["firmware"]="2.2.0-buzzer";doc["bootId"]=bootId;doc["sessionId"]=sessionId;
        doc["reportSequence"]=++reportSequence;doc["uptimeMs"]=millis();
        auto capabilities=doc["capabilities"].to<JsonArray>();
        for(const char *cap:{"SET_LED","GET_STATUS","LED_TEST","TEST_MODE","HARDWARE_EVENTS","HAND_ACCESS_ESTIMATE","SILENCE_REMINDER","BUZZER_TEST"})capabilities.add(cap);
        if(reportSequence==1)doc["acks"].to<JsonArray>();
        String payload,response;serializeJson(doc,payload);int status=https(config,"exchange/",&payload,response);lastHttp.store(status);
        JsonDocument check;
        if(status==200&&!deserializeJson(check,response)&&check["schema"]==2&&check["sessionId"].as<String>()==sessionId) {
          String *result=new(std::nothrow) String(std::move(response));
          if(result&&xQueueSend(controlResponses,&result,0)!=pdTRUE)delete result;
          controlFailures=0;controlAt=millis()+15000;
        } else {
          if(controlFailures<4)controlFailures++;
          controlAt=millis()+min(uint32_t(120000),uint32_t(15000)<<controlFailures)+(esp_random()%1000);
          // Reconnection starts a new control session: never replay a manual test.
          newControlSession=true;resetControl.store(true);
        }
      }else controlAt=millis()+15000;
    }
    SendJob job;
    if(int32_t(now-retryAt)>=0&&xQueueReceive(jobs,&job,0)==pdTRUE){
      JsonDocument doc;auto &e=job.event;
      doc["id"]=eventId(e);doc["occurrenceId"]=e.occurrenceId;doc["kind"]=kindName(e.kind);doc["slot"]=e.slot;
      if(e.observedAt)doc["observedAt"]=e.observedAt;else doc["observedAt"]=nullptr;
      doc["uptimeMs"]=e.uptime;doc["bootId"]=e.bootId;
      String body,response;serializeJson(doc,body);int status=https(config,"events/",&body,response);
      lastHttp.store(status);JsonDocument ack;
      bool accepted=status==200&&!deserializeJson(ack,response)&&ack["accepted"].as<String>()==eventId(e);
      SendAnswer answer={job.index,accepted,status};xQueueSend(answers,&answer,portMAX_DELAY);
      retryAt=millis()+(accepted?1000:30000);
    }
    now=millis();
    if(int32_t(now-planAt)>=0&&uxQueueMessagesWaiting(plans)==0){
      String response;int status=https(config,"plan/",nullptr,response);lastHttp.store(status);
      if(status==200){String *result=new(std::nothrow) String(std::move(response));if(result&&xQueueSend(plans,&result,0)!=pdTRUE)delete result;}
      planAt=millis()+60000;
    }
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}
void pruneLedger(int64_t now) {
  if(!now)return;
  uint16_t keep=0;
  for(uint16_t i=0;i<disk.ledgerCount;i++)
    if(disk.ledger[i].at>=now-int64_t(2)*86400000)disk.ledger[keep++]=disk.ledger[i];
  disk.ledgerCount=keep;
}
bool record(PlanRow &plan,uint8_t kind) {
  auto *row=ledger(plan.id,plan.at,true);
  if(!row||!storageHealthy)return storageHealthy=false;
  if(row->flags&kind)return true;
  EventRecord event={};
  strlcpy(event.occurrenceId,plan.id,sizeof(event.occurrenceId));
  strlcpy(event.bootId,bootId,sizeof(event.bootId));
  event.scheduledAt=plan.at;event.observedAt=epochMs();event.uptime=millis();event.kind=kind;event.slot=plan.slot;
  if(!appendEvent(event))return false;
  row->flags|=kind;
  if(!saveState())return false;
  Serial.printf("Casilla %u: %s guardado localmente\n",plan.slot,kindName(kind));
  return true;
}
bool applyPlan(const String &response) {
  if(!storageHealthy)return false;
  JsonDocument doc;
  if(deserializeJson(doc,response)||doc["schema"]!=1||!doc["occurrences"].is<JsonArray>()||
     !doc["validUntil"].is<int64_t>()||!doc["serverNow"].is<int64_t>())return false;
  auto rows=doc["occurrences"].as<JsonArray>();if(rows.size()>MAX_PLAN)return false;
  const String digest=doc["digest"].as<String>();if(!validId(digest))return false;
  if(abs(doc["serverNow"].as<int64_t>()-epochMs())>120000)return false;
  for(JsonObject row:rows){
    if(!validId(row["id"].as<String>())||!row["at"].is<int64_t>()||!row["slot"].is<int>()||
      row["slot"].as<int>()<1||row["slot"].as<int>()>4||!row["label"].is<const char*>()||!row["person"].is<const char*>())return false;
  }
  if(!strcmp(disk.digest,digest.c_str())&&disk.validUntil==doc["validUntil"].as<int64_t>())return true;
  disk.count=0;
  for(JsonObject row:rows){
    auto &plan=disk.plan[disk.count++];memset(&plan,0,sizeof(plan));
    strlcpy(plan.id,row["id"],sizeof(plan.id));strlcpy(plan.label,row["label"],sizeof(plan.label));
    strlcpy(plan.person,row["person"],sizeof(plan.person));plan.at=row["at"];plan.slot=row["slot"];
  }
  disk.validUntil=doc["validUntil"];
  strlcpy(disk.digest,digest.c_str(),sizeof(disk.digest));
  if(!disk.bornAt)disk.bornAt=epochMs(); // Never replay all historical rows at initial pairing.
  for(uint8_t i=0;i<4;i++){
    disk.stock[i]=doc["stocks"][i]["stock"]|0;disk.threshold[i]=doc["stocks"][i]["threshold"]|0;
  }
  pruneLedger(epochMs());
  return saveState();
}
ControlResult silenceCurrentReminder(const RemoteCommand &command) {
  const uint8_t index=command.slot-1;
  ControlResult target=remoteControl.reminderTarget(command,activeOccurrenceIds[index]);
  if(target!=RESULT_OK)return target;
  const int64_t epoch=epochMs();
  PlanRow *plan=nullptr;
  for(uint16_t i=0;i<disk.count;i++)if(disk.plan[i].slot==command.slot&&!strcmp(disk.plan[i].id,command.occurrenceId))plan=&disk.plan[i];
  if(!plan||!epoch||epoch<plan->at||epoch-plan->at>LATE_MS)return RESULT_NO_REMINDER;
  // Recheck the schedule at execution time, not the time of the last report.
  for(uint16_t i=0;i<disk.count;i++)if(disk.plan[i].slot==command.slot&&disk.plan[i].at>plan->at&&disk.plan[i].at<=epoch)return RESULT_REMINDER_CHANGED;
  auto *row=ledger(plan->id,plan->at);
  if(!row||!(row->flags&ALERT)||(row->flags&ACCESS))return RESULT_NO_REMINDER;
  if(row->flags&SILENCED)return RESULT_OK;
  if(!record(*plan,SILENCED))return RESULT_STORAGE;
  recordHardware(HW_SILENCED,command.slot,true,ORIGIN_REMOTE);
  return RESULT_OK;
}
void updateReminderState(uint8_t index,PlanRow *plan) {
  auto *row=plan?ledger(plan->id,plan->at):nullptr;
  const bool available=row&&!(row->flags&ACCESS);
  if(available)strlcpy(activeOccurrenceIds[index],plan->id,sizeof(activeOccurrenceIds[index]));else activeOccurrenceIds[index][0]=0;
  reminderSilenced[index]=available&&(row->flags&SILENCED);
  reminderActive[index]=available&&!reminderSilenced[index];
}
void sensorsAndAlerts() {
  const uint32_t now=millis();const int64_t epoch=epochMs();
  PlanRow *active[4]={};
  bool low[4];xSemaphoreTake(configLock,portMAX_DELAY);for(uint8_t i=0;i<4;i++)low[i]=cfg.activeLow[i];xSemaphoreGive(configLock);
  for(uint8_t i=0;i<4;i++){
    if(sensors[i].update(digitalRead(SENSOR_PINS[i])==HIGH,now))recordHardware(HW_SENSOR,i+1,sensors[i].value()!=low[i],
      remoteControl.testing(now)||remoteControl.origin(i,now)==ORIGIN_TEST?ORIGIN_TEST:ORIGIN_IDLE);
    buttons[i].update(digitalRead(BUTTON_PINS[i])==LOW,now);
  }
  if(storageHealthy)for(uint16_t i=0;i<disk.count;i++){
    auto &plan=disk.plan[i];auto *row=ledger(plan.id,plan.at);
    if(epoch&&epoch<disk.validUntil&&plan.at>=disk.bornAt&&epoch>=plan.at&&epoch-plan.at<ALERT_MS&&(!row||!(row->flags&ALERT))){
      if(!record(plan,ALERT))storageHealthy=false;
      row=ledger(plan.id,plan.at);
    }
    if(!row||!(row->flags&ALERT)||(row->flags&ACCESS))continue;
    if(epoch&&(epoch<plan.at||epoch-plan.at>LATE_MS))continue;
    uint8_t slot=plan.slot-1;
    // A newer reminder for the same physical slot supersedes late association.
    bool superseded=false;
    for(uint16_t j=0;j<disk.count;j++)if(disk.plan[j].slot==plan.slot&&disk.plan[j].at>plan.at&&epoch&&disk.plan[j].at<=epoch){superseded=true;break;}
    if(!superseded&&(!active[slot]||active[slot]->at<plan.at))active[slot]=&plan;
  }
  bool sound=false;
  for(uint8_t i=0;i<4;i++){updateReminderState(i,active[i]);audibleSlots[i]=false;}
  remoteControl.reconcile(reminderActive,now);trackTestMode(ORIGIN_REMINDER);
  for(uint8_t i=0;i<4;i++){
    PlanRow *plan=active[i];
    bool press=buttons[i].ready()&&buttons[i].value();
    bool edge=press&&!buttonDown[i];buttonDown[i]=press;
    if(edge){recordHardware(HW_BUTTON,i+1,true,remoteControl.testing(now)?ORIGIN_BUTTON_TEST:ORIGIN_IDLE);if(!reminderActive[i])remoteControl.button(i,now);}
    if(!plan){outputLed(i,remoteControl.output(i,now),remoteControl.origin(i,now));candidateId[i][0]=0;armed[i]=false;quietSince[i]=0;continue;}
    if(strcmp(candidateId[i],plan->id)){
      strlcpy(candidateId[i],plan->id,sizeof(candidateId[i]));armed[i]=false;quietSince[i]=0;startedAt[i]=now;
    }
    auto *row=ledger(plan->id,plan->at);
    bool expired=epoch ? epoch-plan->at>=ALERT_MS : uint32_t(now-startedAt[i])>=ALERT_MS;
    if(expired&&!(row->flags&MISSED))record(*plan,MISSED);
    if(edge&&!(row->flags&SILENCED)&&record(*plan,SILENCED))recordHardware(HW_SILENCED,i+1,true,ORIGIN_REMINDER);
    updateReminderState(i,plan);
    const bool stable=sensors[i].settled(now);
    const bool detecting=stable&&(sensors[i].value()!=low[i]); // LOW if activeLow=true.
    if(stable&&!detecting){
      if(!quietSince[i])quietSince[i]=now;
      if(uint32_t(now-quietSince[i])>=500)armed[i]=true;
    }else if(!stable)quietSince[i]=0;
    if(detecting&&armed[i]){
      if(record(*plan,ACCESS)){armed[i]=false;updateReminderState(i,plan);outputLed(i,false,ORIGIN_REMINDER);continue;}
    }
    outputLed(i,reminderActive[i]?reminderVisible(row->flags,now):remoteControl.output(i,now),
              reminderActive[i]?ORIGIN_REMINDER:remoteControl.origin(i,now));
    audibleSlots[i]=storageHealthy&&reminderAudible(row->flags);
    sound|=audibleSlots[i];
  }
  const bool testing=storageHealthy&&!sound&&remoteControl.buzzerTesting(now);
  const bool sounding=storageHealthy&&(sound||testing);
  const OutputOrigin origin=!storageHealthy?ORIGIN_SAFETY:sound?ORIGIN_REMINDER:testing?ORIGIN_TEST:ORIGIN_IDLE;
  buzzerOutput=sounding&&(testing||(now/500)%2);
  digitalWrite(BUZZER_PIN,buzzerOutput?HIGH:LOW);
  if(sounding!=buzzerActive||origin!=buzzerOrigin)recordHardware(HW_BUZZER,0,sounding,origin);
  buzzerActive=sounding;buzzerOrigin=origin;
}
void screen() {
  if(uint32_t(millis()-lastScreen)<500)return;lastScreen=millis();
  String first="DispenSalud",second;
  if(!storageHealthy){first="Revisar memoria";second="No borre datos";}
  else if(portalOpen){first="WiFi 192.168.4.1";xSemaphoreTake(configLock,portMAX_DELAY);second=cfg.apPassword;xSemaphoreGive(configLock);}
  else if(!clockTrusted.load()){first="Verificando hora";second="Conecte WiFi";}
  else if(remoteControl.testing(millis())){first="PRUEBA BOTONES";second=String(remoteControl.remaining(millis())/1000)+"s - Sin tomas";}
  else if(epochMs()>=disk.validUntil){first="Agenda no vigente";second="Sincronice WiFi";}
  else {
    for(uint8_t i=0;i<4;i++)if(candidateId[i][0]){
      auto *row=ledger(candidateId[i],0);if(row&&!(row->flags&ACCESS)){first="Casilla "+String(i+1);second=(row->flags&MISSED)?"Acceso pendiente":"Abra su casilla";break;}
    }
    if(second.isEmpty()){
      struct tm info;time_t stamp=time(nullptr);localtime_r(&stamp,&info);char text[17];strftime(text,sizeof(text),"%H:%M  %d/%m",&info);second=text;
      if(lastHttp.load()==401||lastHttp.load()==403)first="Revise vinculac.";
      else if(WiFi.status()!=WL_CONNECTED)first="Sin red: agenda";
      else if(disk.ackCount<logCount)first="Enviando eventos";
      else for(uint8_t i=0;i<4;i++)if(disk.stock[i]<=disk.threshold[i]){
        bool assigned=false;for(uint16_t j=0;j<disk.count;j++)assigned|=disk.plan[j].slot==i+1;
        if(assigned){first="Reponer casilla "+String(i+1);break;}
      }
    }
  }
  first=first.substring(0,16);second=second.substring(0,16);
  while(first.length()<16)first+=' ';while(second.length()<16)second+=' ';
  lcd.setCursor(0,0);lcd.print(first);lcd.setCursor(0,1);lcd.print(second);
}
bool blankFilesystem() {
  auto *part=esp_partition_find_first(ESP_PARTITION_TYPE_DATA,ESP_PARTITION_SUBTYPE_DATA_SPIFFS,"spiffs");
  if(!part)return false;
  uint8_t data[512];
  for(size_t at=0;at<part->size;at+=sizeof(data)){
    const size_t bytes=min(sizeof(data),size_t(part->size-at));
    if(esp_partition_read(part,at,data,bytes)!=ESP_OK)return false;
    for(size_t i=0;i<bytes;i++)if(data[i]!=0xff)return false;
  }
  return true;
}
void setup() {
  Serial.begin(115200);
  snprintf(bootId,sizeof(bootId),"%08lx%08lx",(unsigned long)esp_random(),(unsigned long)esp_random());
  digitalWrite(BUZZER_PIN,LOW);pinMode(BUZZER_PIN,OUTPUT);
  for(uint8_t i=0;i<4;i++){digitalWrite(LED_PINS[i],LOW);pinMode(LED_PINS[i],OUTPUT);pinMode(SENSOR_PINS[i],INPUT);pinMode(BUTTON_PINS[i],INPUT_PULLUP);}
  Wire.begin(21,22);Wire.setTimeOut(20);lcd.init();lcd.backlight();
  configLock=xSemaphoreCreateMutex();plans=xQueueCreate(1,sizeof(String*));jobs=xQueueCreate(1,sizeof(SendJob));answers=xQueueCreate(1,sizeof(SendAnswer));
  controlReports=xQueueCreate(1,sizeof(String*));controlResponses=xQueueCreate(1,sizeof(String*));
  if(!configLock||!plans||!jobs||!answers||!controlReports||!controlResponses){lcd.print("Memoria no lista");return;}
  loadConfig();
  storageHealthy=loadStorage();
  // Only initialize a completely erased partition, never a failed existing volume.
  if(!storageHealthy&&blankFilesystem()&&LittleFS.format())storageHealthy=loadStorage();
  if(storageHealthy)hardwareHealthy=loadHardware(preferences);
  remoteControl.floor(preferences.getULong64("controlSeq",0));
  WiFi.mode(WIFI_STA);
  setupPortal();
  if(cfg.ssid.isEmpty()||cfg.deviceId.isEmpty())openPortal();
  if(xTaskCreatePinnedToCore(networkTask,"network",12288,nullptr,1,nullptr,0)!=pdPASS)storageHealthy=false;
  Serial.println("DispenSalud listo. Solo registra acceso; no confirma ingestion.");
}
void loop() {
  if(!configLock||!plans||!jobs||!answers||!controlReports||!controlResponses){delay(10);return;}
  portal.handleClient();
  uint32_t now=millis();
  if(portalOpen&&(uint32_t(now-portalSince)>300000||(portalCloseAt&&int32_t(now-portalCloseAt)>=0))){
    portal.stop();WiFi.softAPdisconnect(true);portalOpen=false;portalCloseAt=0;
  }
  if(buttons[0].ready()&&buttons[3].ready()&&buttons[0].value()&&buttons[3].value()){
    if(!heldSince)heldSince=now;if(uint32_t(now-heldSince)>=5000)openPortal();
  }else heldSince=0;
  if(resetControl.exchange(false)){
    clearRemoteOutputs();String *old=nullptr;while(xQueueReceive(controlResponses,&old,0)==pdTRUE)delete old;
  }
  sensorsAndAlerts();
  String *controlResponse=nullptr;
  if(xQueueReceive(controlResponses,&controlResponse,0)==pdTRUE){applyControlResponse(*controlResponse);delete controlResponse;sensorsAndAlerts();}
  if(controlWanted.exchange(false))makeControlReport();
  static bool inflight=false;
  SendAnswer answer;
  if(xQueueReceive(answers,&answer,0)==pdTRUE){
    if(answer.accepted&&answer.index==disk.ackCount){disk.ackCount++;if(!saveState())storageHealthy=false;}
    inflight=false;
  }
  String *response=nullptr;
  if(xQueueReceive(plans,&response,0)==pdTRUE){applyPlan(*response);delete response;}
  if(storageHealthy&&!inflight&&disk.ackCount<logCount&&clockTrusted.load()&&WiFi.status()==WL_CONNECTED){
    SendJob job={};job.index=disk.ackCount;
    if(!readEvent(job.index,job.event))storageHealthy=false;
    else if(xQueueSend(jobs,&job,0)==pdTRUE)inflight=true;
  }
  if(storageHealthy&&!inflight&&disk.ackCount==logCount&&!compactAcknowledged())storageHealthy=false;
  screen();delay(5);
}

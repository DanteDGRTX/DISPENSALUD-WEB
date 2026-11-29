#pragma once
#include <stdint.h>
#include <string.h>

// Pure control policy, shared by the sketch and host regression tests.
// Reminder output is always selected by the caller before temporary outputs.
enum ControlAction : uint8_t { SET_LED_COMMAND, STATUS_COMMAND, LED_TEST_COMMAND, TEST_MODE_COMMAND, SILENCE_COMMAND, BUZZER_TEST_COMMAND };
enum OutputOrigin : uint8_t { ORIGIN_IDLE, ORIGIN_REMINDER, ORIGIN_REMOTE, ORIGIN_TEST, ORIGIN_BUTTON_TEST, ORIGIN_SAFETY };
enum ControlResult : uint8_t { RESULT_OK, RESULT_REMINDER, RESULT_EXPIRED, RESULT_STALE, RESULT_STORAGE, RESULT_INVALID, RESULT_CLOCK, RESULT_TEST_MODE, RESULT_NO_REMINDER, RESULT_REMINDER_CHANGED };
struct RemoteCommand {
  uint64_t sequence;
  int64_t expiresAt;
  uint32_t duration;
  ControlAction action;
  uint8_t slot;
  bool on, enabled;
  char occurrenceId[65] = {};
};
class RemoteControl {
 public:
  uint64_t highest = 0;
  void reset() { mode_=false; buzzerTest_=false; for (auto &output:outputs_)output.active=false; }
  void floor(uint64_t value) { if(value>highest)highest=value; }
  bool testing(uint32_t now) const { return mode_ && before(now,modeUntil_); }
  uint32_t remaining(uint32_t now) const { return testing(now)?modeUntil_-now:0; }
  bool buzzerTesting(uint32_t now) const { return buzzerTest_ && before(now,buzzerUntil_); }
  uint32_t buzzerRemaining(uint32_t now) const { return buzzerTesting(now)?buzzerUntil_-now:0; }
  ControlResult reminderTarget(const RemoteCommand &command,const char *currentId) const {
    if(!currentId||!currentId[0])return RESULT_NO_REMINDER;
    return strcmp(command.occurrenceId,currentId)==0?RESULT_OK:RESULT_REMINDER_CHANGED;
  }
  void reconcile(const bool reminders[4],uint32_t now) {
    bool any=false;for(uint8_t i=0;i<4;i++)any|=reminders[i];
    if(any||!buzzerTesting(now))buzzerTest_=false;
    if(mode_&&(!testing(now)||any)) {
      mode_=false;
      for(auto &output:outputs_)if(output.origin==ORIGIN_BUTTON_TEST)output.active=false;
    }
    for(uint8_t i=0;i<4;i++)if(reminders[i]||(outputs_[i].active&&!before(now,outputs_[i].until)))outputs_[i].active=false;
  }
  ControlResult check(const RemoteCommand &command,const bool reminders[4],uint32_t now,int64_t epoch) const {
    if(command.sequence<=highest)return RESULT_STALE;
    if(!epoch)return RESULT_CLOCK;
    if(command.expiresAt<=epoch)return RESULT_EXPIRED;
    if(command.action>BUZZER_TEST_COMMAND)return RESULT_INVALID;
    if(command.action==SET_LED_COMMAND&&(command.slot<1||command.slot>4||command.duration<1000||command.duration>30000))return RESULT_INVALID;
    if(command.action==LED_TEST_COMMAND&&(command.duration<1000||command.duration>10000))return RESULT_INVALID;
    if(command.action==TEST_MODE_COMMAND&&(command.duration<1000||command.duration>120000))return RESULT_INVALID;
    if(command.action==BUZZER_TEST_COMMAND&&(command.duration<100||command.duration>2000))return RESULT_INVALID;
    if(command.action==SILENCE_COMMAND) {
      if(command.slot<1||command.slot>4||command.occurrenceId[64])return RESULT_INVALID;
      for(uint8_t i=0;i<64;i++)if(!((command.occurrenceId[i]>='0'&&command.occurrenceId[i]<='9')||(command.occurrenceId[i]>='a'&&command.occurrenceId[i]<='f')))return RESULT_INVALID;
      return RESULT_OK; // The caller must also match the current occurrence before persisting SILENCED.
    }
    if(command.action==STATUS_COMMAND)return RESULT_OK;
    bool any=false;for(uint8_t i=0;i<4;i++)any|=reminders[i];
    if((command.action==SET_LED_COMMAND&&reminders[command.slot-1])||
       (command.action==LED_TEST_COMMAND&&any)||
       (command.action==BUZZER_TEST_COMMAND&&any)||
       (command.action==TEST_MODE_COMMAND&&command.enabled&&any))return RESULT_REMINDER;
    if(testing(now)&&(command.action==SET_LED_COMMAND||command.action==LED_TEST_COMMAND))return RESULT_TEST_MODE;
    return RESULT_OK;
  }
  // Call only after persisting sequence and check()==OK. GPIO is applied in loop().
  void apply(const RemoteCommand &command,uint32_t now,int64_t epoch) {
    highest=command.sequence;
    const uint32_t available=uint32_t(command.expiresAt-epoch>120000?120000:command.expiresAt-epoch);
    const uint32_t duration=command.duration<available?command.duration:available;
    if(command.action==SET_LED_COMMAND)set(command.slot-1,command.on,ORIGIN_REMOTE,now+duration);
    if(command.action==LED_TEST_COMMAND)for(uint8_t i=0;i<4;i++)set(i,true,ORIGIN_TEST,now+duration);
    if(command.action==SILENCE_COMMAND)outputs_[command.slot-1].active=false;
    if(command.action==BUZZER_TEST_COMMAND){buzzerTest_=true;buzzerUntil_=now+duration;}
    if(command.action==TEST_MODE_COMMAND) {
      reset();mode_=command.enabled;
      // Delivery deadline and mode duration are separate. No mode survives reconnect.
      if(mode_)modeUntil_=now+command.duration;
    }
  }
  void button(uint8_t index,uint32_t now) { if(index<4&&testing(now))set(index,true,ORIGIN_BUTTON_TEST,now+2000); }
  bool output(uint8_t index,uint32_t now) const { return index<4&&outputs_[index].active&&before(now,outputs_[index].until)&&outputs_[index].on; }
  OutputOrigin origin(uint8_t index,uint32_t now) const { return index<4&&outputs_[index].active&&before(now,outputs_[index].until)?outputs_[index].origin:ORIGIN_IDLE; }
 private:
  struct Output { uint32_t until=0;bool active=false,on=false;OutputOrigin origin=ORIGIN_IDLE; } outputs_[4];
  bool mode_=false;uint32_t modeUntil_=0;
  bool buzzerTest_=false;uint32_t buzzerUntil_=0;
  static bool before(uint32_t now,uint32_t until) { return int32_t(now-until)<0; }
  void set(uint8_t index,bool on,OutputOrigin origin,uint32_t until) { outputs_[index]={until,true,on,origin}; }
};

#include <cassert>
#include <iostream>
#include "RemoteControl.h"
#include "StableInput.h"
#include "ReminderPolicy.h"

int main() {
  bool reminders[4]={false,false,false,false};
  RemoteControl policy;
  RemoteCommand command={1,60000,30000,SET_LED_COMMAND,1,true,false};
  assert(policy.check(command,reminders,1000,10000)==RESULT_OK);
  policy.apply(command,1000,10000);
  assert(policy.output(0,1001));assert(!policy.output(1,1001));
  assert(policy.check(command,reminders,1002,10001)==RESULT_STALE);
  command.sequence=2;command.on=false;
  policy.apply(command,1002,10001);assert(!policy.output(0,1003));
  command.sequence=1;command.on=true;
  assert(policy.check(command,reminders,1004,10002)==RESULT_STALE);
  command.sequence=3;reminders[0]=true;
  assert(policy.check(command,reminders,1004,10002)==RESULT_REMINDER);
  command.action=LED_TEST_COMMAND;command.duration=5000;
  assert(policy.check(command,reminders,1004,10002)==RESULT_REMINDER);
  command.action=TEST_MODE_COMMAND;command.enabled=true;command.duration=60000;
  assert(policy.check(command,reminders,1004,10002)==RESULT_REMINDER);
  reminders[0]=false;policy.apply(command,1004,10002);assert(policy.testing(1005));
  for(uint8_t slot=0;slot<4;slot++) {policy.button(slot,2000);assert(policy.output(slot,2001));assert(policy.origin(slot,2001)==ORIGIN_BUTTON_TEST);}
  policy.reconcile(reminders,4001);for(uint8_t slot=0;slot<4;slot++)assert(!policy.output(slot,4001));
  command.sequence=4;command.action=SET_LED_COMMAND;command.slot=2;command.duration=30000;
  assert(policy.check(command,reminders,4002,12000)==RESULT_TEST_MODE);
  reminders[2]=true;policy.reconcile(reminders,4003);assert(!policy.testing(4003));
  reminders[2]=false;
  assert(policy.check(command,reminders,4004,0)==RESULT_CLOCK);
  assert(policy.check(command,reminders,4004,60000)==RESULT_EXPIRED);
  command.slot=0;assert(policy.check(command,reminders,4004,12000)==RESULT_INVALID);
  command.slot=2;command.duration=999999;assert(policy.check(command,reminders,4004,12000)==RESULT_INVALID);
  command.duration=30000;command.expiresAt=12050;
  assert(policy.check(command,reminders,4004,12000)==RESULT_OK);
  policy.apply(command,4004,12000);assert(policy.output(1,4005));assert(!policy.output(1,4054));
  policy.reset();assert(!policy.output(1,4005));assert(!policy.testing(4005));
  RemoteControl timedMode;
  RemoteCommand mode={1,100000,60000,TEST_MODE_COMMAND,0,false,true};
  timedMode.apply(mode,1000,20000);assert(timedMode.testing(60999));assert(!timedMode.testing(61000));
  timedMode.reconcile(reminders,61000);assert(!timedMode.output(0,61000));
  mode.sequence=2;timedMode.apply(mode,62000,30000);assert(timedMode.testing(62001));
  mode.sequence=3;mode.enabled=false;timedMode.apply(mode,62002,30002);assert(!timedMode.testing(62003));
  RemoteControl reboot;reboot.floor(4);command.sequence=4;
  assert(reboot.check(command,reminders,0,12000)==RESULT_STALE);
  command.sequence=5;command.expiresAt=100000;command.duration=5000;command.action=LED_TEST_COMMAND;
  reboot.apply(command,0xfffffff0u,13000);
  assert(reboot.output(0,0xfffffff1u));assert(reboot.output(3,100u));assert(!reboot.output(0,5000u));
  StableInput button(40),sensor(200);
  assert(!button.update(false,0));assert(button.update(false,40));
  assert(!button.update(true,50));assert(!button.update(false,60));assert(!button.update(true,70));
  assert(!button.update(true,109));assert(button.update(true,110));assert(!button.update(true,111));
  assert(!sensor.update(false,0));assert(sensor.update(false,200));
  assert(!sensor.update(true,210));assert(!sensor.update(false,250));assert(!sensor.update(true,300));
  assert(!sensor.update(true,499));assert(sensor.update(true,500));assert(sensor.value());
  RemoteControl sound;
  RemoteCommand beep={1,100000,500,BUZZER_TEST_COMMAND,0,false,false};
  for(auto &r:reminders)r=false;
  assert(sound.check(beep,reminders,100,10000)==RESULT_OK);
  sound.apply(beep,100,10000);assert(sound.buzzerTesting(599));assert(!sound.buzzerTesting(600));
  beep.sequence=2;beep.duration=2001;assert(sound.check(beep,reminders,100,10000)==RESULT_INVALID);
  beep.duration=500;reminders[1]=true;assert(sound.check(beep,reminders,100,10000)==RESULT_REMINDER);
  sound.reconcile(reminders,101);assert(!sound.buzzerTesting(102));
  reminders[1]=false;sound.apply(beep,0xfffffff0u,10000);assert(sound.buzzerTesting(100));assert(!sound.buzzerTesting(500));
  sound.reset();assert(!sound.buzzerTesting(100));
  RemoteCommand mute={3,100000,0,SILENCE_COMMAND,1,false,false};
  memset(mute.occurrenceId,'a',64);mute.occurrenceId[64]=0;
  assert(sound.check(mute,reminders,100,10000)==RESULT_OK);
  assert(sound.reminderTarget(mute,mute.occurrenceId)==RESULT_OK);
  assert(sound.reminderTarget(mute,"")==RESULT_NO_REMINDER);
  char newer[65];memset(newer,'b',64);newer[64]=0;
  assert(sound.reminderTarget(mute,newer)==RESULT_REMINDER_CHANGED);
  assert(sound.check(mute,reminders,100,100000)==RESULT_EXPIRED);
  assert(sound.check(mute,reminders,100,0)==RESULT_CLOCK);
  sound.apply(mute,100,10000);assert(sound.check(mute,reminders,100,10000)==RESULT_STALE);
  uint8_t flags[4]={ALERT,ALERT,0,0};flags[0]|=SILENCED;
  assert(!reminderAudible(flags[0])&&!reminderVisible(flags[0],100));
  assert(reminderAudible(flags[1])&&reminderVisible(flags[1],100));
  flags[0]=ALERT;assert(reminderAudible(flags[0])); // A later occurrence starts unmuted.
  flags[0]|=MISSED;assert(!reminderAudible(flags[0]));
  flags[1]|=ACCESS;assert(!reminderVisible(flags[1],100));
  std::cout << "{\"passed\":true,\"scope\":\"actual firmware control policy and StableInput host execution\",\"physicalHardware\":false}" << std::endl;
}

#pragma once
#include <stdint.h>

// Keep stored flag values stable: firmware updates must preserve the ledger.
enum EventKind : uint8_t { ALERT = 1, SILENCED = 2, ACCESS = 4, MISSED = 8 };
inline bool reminderAudible(uint8_t flags) { return !(flags & (SILENCED | ACCESS | MISSED)); }
inline bool reminderVisible(uint8_t flags, uint32_t now) {
  return !(flags & (SILENCED | ACCESS)) && (!(flags & MISSED) || (now / 700) % 2);
}

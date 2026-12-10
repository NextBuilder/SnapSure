#pragma once

#include <Arduino.h>

// Turns one dock's field magnitude into park and pick events with their timing.
struct DockEvent {
  enum Kind { NONE, PARK, PICK } kind = NONE;
  float ms = 0;
  float field = 0;
};

class Dock {
 public:
  enum State { UNKNOWN, EMPTY, ARRIVING, DOCKED, LEAVING };

  static constexpr float PRESENT_MIN_MT = 3.0f;   // below this nothing magnetic is near the dock
  static constexpr float STABLE_BAND = 0.02f;     // a park is settled when the field stays within ±2 %
  static constexpr uint32_t STABLE_US = 20000;    // for 20 ms
  static constexpr float LEAVE_DROP = 0.90f;      // a pick starts when the field drops 10 %

  DockEvent update(float field, uint32_t nowUs) {
    DockEvent ev;
    const float present = max(PRESENT_MIN_MT, 0.3f * reference_);
    switch (state_) {
      case UNKNOWN:
      case EMPTY:
        if (field > present) {
          state_ = state_ == UNKNOWN ? DOCKED : ARRIVING;
          arriveUs_ = nowUs;
          startStable(field, nowUs);
          if (state_ == DOCKED) docked_ = field;
        } else {
          state_ = EMPTY;
        }
        break;
      case ARRIVING:
        if (field < 0.6f * present) {
          state_ = EMPTY;
        } else if (fabsf(field - stableMean_) > STABLE_BAND * stableMean_) {
          startStable(field, nowUs);
        } else {
          stableMean_ += (field - stableMean_) * 0.2f;
          if (nowUs - stableSinceUs_ >= STABLE_US) {
            state_ = DOCKED;
            docked_ = stableMean_;
            reference_ = reference_ == 0 ? docked_ : max(reference_ * 0.99f, docked_);
            ev.kind = DockEvent::PARK;
            ev.ms = (stableSinceUs_ - arriveUs_) / 1000.0f;
            ev.field = docked_;
          }
        }
        break;
      case DOCKED:
        docked_ += (field - docked_) * 0.01f;
        if (field < LEAVE_DROP * docked_) {
          state_ = LEAVING;
          leaveUs_ = nowUs;
        }
        break;
      case LEAVING:
        if (field < present) {
          state_ = EMPTY;
          ev.kind = DockEvent::PICK;
          ev.ms = (nowUs - leaveUs_) / 1000.0f;
        } else if (field > 0.97f * docked_) {
          state_ = DOCKED;
        }
        break;
    }
    field_ = field;
    return ev;
  }

  float field() const { return field_; }
  bool docked() const { return state_ == DOCKED || state_ == LEAVING; }
  const char *stateName() const {
    switch (state_) {
      case DOCKED:
      case LEAVING: return "docked";
      case EMPTY: return "empty";
      case ARRIVING: return "arriving";
      default: return "unknown";
    }
  }

 private:
  void startStable(float field, uint32_t nowUs) {
    stableMean_ = field;
    stableSinceUs_ = nowUs;
  }

  State state_ = UNKNOWN;
  float field_ = 0, docked_ = 0, reference_ = 0, stableMean_ = 0;
  uint32_t arriveUs_ = 0, leaveUs_ = 0, stableSinceUs_ = 0;
};

#pragma once

#include <Arduino.h>
#include <Wire.h>

// Minimal TI TMAG5273 driver: continuous X/Y/Z conversion, read as millitesla.
class Tmag5273 {
 public:
  explicit Tmag5273(uint8_t address) : address_(address) {}

  bool begin(TwoWire &wire) {
    wire_ = &wire;
    uint8_t lsb = 0, msb = 0, id = 0;
    if (!read(MANUFACTURER_ID_LSB, &lsb, 1) || !read(MANUFACTURER_ID_MSB, &msb, 1) || !read(DEVICE_ID, &id, 1)) return false;
    if (lsb != 0x49 || msb != 0x54) return false;
    rangeMt_ = (id & 0x03) == 1 ? 40.0f : 133.0f;
    return write(DEVICE_CONFIG_1, 0x01 << 2)      // 2x averaging
           && write(SENSOR_CONFIG_1, 0x07 << 4)   // X, Y and Z
           && write(SENSOR_CONFIG_2, 0x00)        // low range on every axis
           && write(INT_CONFIG_1, 0x01)           // INT pin is not wired
           && write(DEVICE_CONFIG_2, 0x02);       // continuous measurement
  }

  bool readField(float &x, float &y, float &z) {
    uint8_t raw[6];
    if (!read(X_MSB_RESULT, raw, sizeof raw)) return false;
    const float scale = rangeMt_ / 32768.0f;
    x = int16_t(raw[0] << 8 | raw[1]) * scale;
    y = int16_t(raw[2] << 8 | raw[3]) * scale;
    z = int16_t(raw[4] << 8 | raw[5]) * scale;
    return true;
  }

  uint8_t address() const { return address_; }
  float rangeMt() const { return rangeMt_; }

 private:
  enum : uint8_t {
    DEVICE_CONFIG_1 = 0x00,
    DEVICE_CONFIG_2 = 0x01,
    SENSOR_CONFIG_1 = 0x02,
    SENSOR_CONFIG_2 = 0x03,
    INT_CONFIG_1 = 0x08,
    DEVICE_ID = 0x0D,
    MANUFACTURER_ID_LSB = 0x0E,
    MANUFACTURER_ID_MSB = 0x0F,
    X_MSB_RESULT = 0x12,
  };

  bool write(uint8_t reg, uint8_t value) {
    wire_->beginTransmission(address_);
    wire_->write(reg);
    wire_->write(value);
    return wire_->endTransmission() == 0;
  }

  bool read(uint8_t reg, uint8_t *out, size_t len) {
    wire_->beginTransmission(address_);
    wire_->write(reg);
    if (wire_->endTransmission(false) != 0) return false;
    if (wire_->requestFrom(address_, uint8_t(len)) != len) return false;
    for (size_t i = 0; i < len; i++) out[i] = wire_->read();
    return true;
  }

  uint8_t address_;
  TwoWire *wire_ = nullptr;
  float rangeMt_ = 133.0f;
};

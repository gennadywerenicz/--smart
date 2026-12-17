/* Шлюз UART -> MQTT для учебного стенда низкого напряжения.
   ESP32 классический: Serial2 RX=GPIO16, TX=GPIO17 (проверь свою плату,
   на ESP32-S3/C3 пины другие). G474 TX -> ESP32 RX, земли общие, уровни 3.3 В.
   Команды обратно в МК шлюз НЕ передаёт: только телеметрия и статус. */
#include <WiFi.h>
#include <PubSubClient.h>
#include "config.h"
WiFiClient net; PubSubClient mqtt(net);
unsigned long lastTry = 0;
void ensureConnected() {
  if (WiFi.status() != WL_CONNECTED) {
    WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    return; /* не блокируемся в цикле, loop() продолжит работу */
  }
  if (!mqtt.connected() && millis() - lastTry > 3000) {
    lastTry = millis();
    /* LWT: брокер сам опубликует offline, если шлюз пропадёт */
    mqtt.connect("esp32-stand-1", MQTT_USER, MQTT_PASSWORD,
                 MQTT_TOPIC_STATUS, 1, true, "offline");
    if (mqtt.connected()) mqtt.publish(MQTT_TOPIC_STATUS, "online", true);
  }
}
void setup() {
  Serial.begin(115200);
  Serial2.begin(115200, SERIAL_8N1, 16, 17);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512); /* PubSubClient по умолчанию 256 байт на пакет */
}
void loop() {
  ensureConnected(); mqtt.loop();
  if (Serial2.available()) {
    String line = Serial2.readStringUntil('\n'); line.trim();
    if (line.length() && mqtt.connected())
      mqtt.publish(MQTT_TOPIC_CURRENT, line.c_str(), false); /* телеметрия QoS0 */
  }
}

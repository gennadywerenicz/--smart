"""6.4 Telegram-оповещение. Токен только из окружения, не в коде и не в Git.
Запуск: TELEGRAM_TOKEN=... TELEGRAM_CHAT_ID=... python3 bot.py
Команд мотору бот НЕ шлёт: только оповещение о стенде."""
import json,os
import requests
import argparse,os
import paho.mqtt.client as mqtt
def client(cid):
    # paho-mqtt 2.x требует CallbackAPIVersion; в 1.x этого аргумента нет.
    return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
def broker_args(p):
    p.add_argument("--host",default=os.environ.get("MQTT_HOST","localhost"))
    p.add_argument("--port",type=int,default=int(os.environ.get("MQTT_PORT","1883")))
    p.add_argument("--user",default=os.environ.get("MQTT_USER"))
    p.add_argument("--password",default=os.environ.get("MQTT_PASSWORD"))
def connect(c,a):
    if a.user: c.username_pw_set(a.user,a.password)
    c.connect(a.host,a.port,60)
TOKEN=os.environ.get("TELEGRAM_TOKEN"); CHAT=os.environ.get("TELEGRAM_CHAT_ID")
LIMIT=float(os.environ.get("CURRENT_LIMIT","50"))
def send(text):
    if not TOKEN or not CHAT: print("Нет TELEGRAM_TOKEN/CHAT_ID:",text); return
    try:
        r=requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                        json={"chat_id":CHAT,"text":text},timeout=5); r.raise_for_status()
    except requests.RequestException as e: print("Telegram не отправился:",e)
def parse_current(payload):
    text=payload.decode("utf-8","replace").strip()
    try: return float(json.loads(text)["i"])
    except (ValueError,KeyError,TypeError): return float(text)
def main():
    p=argparse.ArgumentParser(); broker_args(p); p.add_argument("--topic",default="stand/1/current")
    a=p.parse_args(); c=client("kruzhok-bot")
    def on_msg(cl,u,msg):
        try: cur=parse_current(msg.payload)
        except ValueError: print("Не число:",msg.payload); return
        print(msg.topic,cur)
        if cur>LIMIT: send(f"АВАРИЯ СТЕНДА: ток {cur:.1f} А выше {LIMIT:.1f} А")
    c.on_message=on_msg; connect(c,a); c.subscribe(a.topic,qos=0); c.loop_forever()
if __name__=="__main__": main()

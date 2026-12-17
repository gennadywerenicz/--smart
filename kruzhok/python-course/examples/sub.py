"""5.1 Подписка, QoS 1 для командного топика задаётся при подписке отдельно."""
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
def main():
    p=argparse.ArgumentParser(); broker_args(p); p.add_argument("--topic",default="test/#")
    a=p.parse_args(); c=client("kruzhok-sub")
    c.on_message=lambda cl,u,msg: print(msg.topic,msg.payload.decode("utf-8","replace"))
    connect(c,a); c.subscribe(a.topic,qos=0); c.loop_forever()
if __name__=="__main__": main()

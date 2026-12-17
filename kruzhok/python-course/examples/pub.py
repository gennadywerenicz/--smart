"""5.1 Публикация телеметрии, QoS 0."""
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
import random,time
def main():
    p=argparse.ArgumentParser(); broker_args(p); p.add_argument("--topic",default="test/current")
    a=p.parse_args(); c=client("kruzhok-pub"); connect(c,a); c.loop_start()
    for _ in range(20):
        info=c.publish(a.topic,f"{random.uniform(10,15):.2f}",qos=0); info.wait_for_publish()
        time.sleep(0.5)
    c.loop_stop(); c.disconnect()
if __name__=="__main__": main()

"""3.1 Логгер JSON в CSV с датой и временем."""
import argparse,csv,datetime,json
from common import add_port_args, open_serial, read_line
def main():
    p=argparse.ArgumentParser(); add_port_args(p); p.add_argument("--out",default="log.csv")
    a=p.parse_args(); ser=open_serial(a)
    with open(a.out,"a",newline="") as f:
        w=csv.writer(f)
        while True:
            line=read_line(ser)
            if line is None: continue
            try: d=json.loads(line)
            except ValueError: print("Мусор:",repr(line)); continue
            now=datetime.datetime.now().isoformat(timespec="seconds")
            w.writerow([now,d.get("i"),d.get("t")]); f.flush(); print(now,d)
if __name__=="__main__": main()

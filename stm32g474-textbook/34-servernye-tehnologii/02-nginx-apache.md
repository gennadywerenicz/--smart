# 02. nginx и Apache на Debian: сайты и статика

## nginx

Установка и проверка:

```sh
sudo apt update && sudo apt install nginx
systemctl status nginx
curl -I http://127.0.0.1/        # приветственная страница
nginx -v
```

Раскладка конфигов Debian: главный `/etc/nginx/nginx.conf`, сайты
лежат в `/etc/nginx/sites-available/`, включённые — симлинки в
`sites-enabled/`. Свой сайт — отдельный файл, дефолтный выключаем,
чтобы не спорил за имя:

```sh
sudo rm /etc/nginx/sites-enabled/default
sudo cp examples/nginx-site.conf /etc/nginx/sites-available/myapp
sudo ln -s /etc/nginx/sites-available/myapp /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

`reload` перечитывает конфиг без разрыва соединений; `restart`
останавливает и запускает заново. После правки конфига — всегда
`nginx -t && reload`, именно в таком порядке и именно с `&&`:
битый конфиг не применится, старый продолжит работать.

Минимальный сайт со статикой и прокси (полный — в
`examples/nginx-site.conf`):

```nginx
server {
    listen 80;
    server_name myapp.home.lan;
    root /var/www/myapp;
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
    }
    location / {
        try_files $uri $uri/ =404;
    }
}
```

Ловушка `proxy_pass` с косой чертой: `proxy_pass http://127.0.0.1:8000;`
передаёт путь как есть (`/api/users`), а
`proxy_pass http://127.0.0.1:8000/;` отрезает префикс location
(придёт `/users`). Половина «приложение не видит свои маршруты» —
эта черта.

Права на статику: файлы читает `www-data`, каталогам нужен `x`
для всех по пути. `403 Forbidden` при живом файле — почти всегда
права на каталог выше, проверяй `namei -l /var/www/myapp/index.html`.

## Apache

```sh
sudo apt install apache2
sudo a2enmod proxy proxy_http headers rewrite   # модули прокси и заголовков
sudo cp examples/apache-site.conf /etc/apache2/sites-available/myapp.conf
sudo a2ensite myapp && sudo a2dissite 000-default
sudo apachectl configtest && sudo systemctl reload apache2
```

Раскладка та же идея: `sites-available`/`sites-enabled`,
`mods-available`/`mods-enabled`, главный `apache2.conf`,
порты в `ports.conf`. Сайт:

```apache
<VirtualHost *:80>
    ServerName myapp.home.lan
    DocumentRoot /var/www/myapp
    ProxyPreserveHost On
    ProxyPass /api/ http://127.0.0.1:8000/api/
    ProxyPassReverse /api/ http://127.0.0.1:8000/api/
</VirtualHost>
```

`.htaccess` — конфиг в папке сайта, который Apache читает на каждый
запрос. Удобно на чужом хостинге, дома лучше всё в VirtualHost:
быстрее и видно целиком. Включается `AllowOverride All` — и это
осознанное решение, а не по умолчанию.

## Общее

- Один сайт — один файл конфига, имя файла = имя сайта. Через год
  сам себе скажешь спасибо.
- Логи по сайту отдельно: `access_log /var/log/nginx/myapp.access.log;`
  и `error_log ... warn;`. Общий лог всех сайтов разбирать больно.
- Лимит тела запроса: nginx по умолчанию режет больше 1 МБ
  (`413 Request Entity Too Large`) — загрузка файлов лечится
  `client_max_body_size 20m;` осознанно, а не «поставь 0».
- Сжатие: `gzip on;` для текста; картинки и видео уже сжаты,
  gzip их только греет процессор.
- Кэш статики: `expires 7d;` для `/static/` и версионирование
  имён файлов при сборке, иначе пользователи неделю видят старое.

Проверка снаружи после каждой правки: `curl -I` по имени сайта и
глазами в `error.log` — там причина, а не только код ответа.

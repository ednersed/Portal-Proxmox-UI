# Раскатка Portal Proxmox UI

Как поставить Portal Proxmox UI в Docker, спрятать за nginx, собрать HA-группу, обновить и откатить.
Все команды выполняются от root (или через `sudo`) на хосте, где будет работать консоль.

Внутренние имена остались от PegaProx, чтобы новая версия вставала поверх старой установки без миграций:
переменные окружения `PEGAPROX_*`, пользователь `pegaprox` внутри образа, файл базы `pegaprox.db`,
заголовки HA `X-PegaProx-*`. Это не ошибка ребрендинга, менять их не нужно.

## 1. Что нужно

- Linux-хост (amd64) с Docker 20.10 или новее.
- Доступ хоста к `ghcr.io` (или к вашему зеркалу, куда вы переложили образ).
- Сетевой доступ хоста к API Proxmox VE (порт 8006) всех кластеров, которыми будете управлять, и к SSH нод (порт 22) для консоли и операций по SSH.
- Для варианта B: nginx на этом же хосте и TLS-сертификат для имени консоли.
- Роль в Proxmox VE с минимальными правами для сервисной учётки: [docs/proxmox-permissions.md](proxmox-permissions.md). Мастер подключения кластера показывает готовый рецепт (пользователь `portal-proxmox@pve`, токен `portal`, роль `PortalProxmoxUI`).

## 2. Доступ к образу

Образ лежит в приватном реестре: `ghcr.io/ednersed/portal-proxmox-ui`.

| Тег | Откуда | Для чего |
|---|---|---|
| `X.Y.Z`, `latest` | git-тег `vX.Y.Z` | релизы |
| `edge`, `sha-<short>` | каждый коммит в `main` | проверка до релиза |

1. Создайте на GitHub токен: Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token (classic). Отметьте только `read:packages`. Скопируйте токен.
2. На хосте войдите в реестр. Токен вводится в ответ на запрос пароля, в историю shell он не попадает:
   ```bash
   docker login ghcr.io -u <ваш-логин-github>
   ```
3. Возьмите digest нужной версии. Его печатает job «Docker image» в сводке запуска GitHub Actions (строка `ghcr.io/…@sha256:…`). Либо так:
   ```bash
   docker buildx imagetools inspect ghcr.io/ednersed/portal-proxmox-ui:X.Y.Z
   ```
4. В проде запускайте образ только по digest: `ghcr.io/ednersed/portal-proxmox-ui@sha256:<digest>`. Тег можно перевесить, digest нельзя.

Дальше в командах `IMAGE` означает эту строку с digest:
```bash
IMAGE='ghcr.io/ednersed/portal-proxmox-ui@sha256:<digest>'
```

## 3. Данные

Всё состояние лежит в `/app/config` внутри контейнера: база (зашифрована SQLCipher), ключ шифрования `.pegaprox.key`, сертификаты, брендинг. Логи в `/app/logs`.

- Используйте именованные тома Docker (`portal-config`, `portal-logs`), как в примерах ниже. Если монтируете каталог хоста, он должен принадлежать пользователю `pegaprox` из образа; его uid покажет `docker run --rm --entrypoint id "$IMAGE"`.
- Ключ `.pegaprox.key` и база живут вместе: без ключа база не читается. Бэкап делайте целиком (раздел 8).

## 4. Вариант A: без прокси, встроенный TLS

Подходит для стенда. Приложение само отдаёт HTTPS на 5000 (самоподписанный сертификат, свой можно загрузить в настройках сервера), консоли VNC и SSH на 5001 и 5002.

```bash
docker run -d --name portal-proxmox-ui --restart unless-stopped \
  -p 5000:5000 -p 5001:5001 -p 5002:5002 \
  -v portal-config:/app/config -v portal-logs:/app/logs \
  "$IMAGE"
```

Откройте `https://<хост>:5000`. При первом входе мастер настройки создаст администратора. Имя `pegaprox` занято внутренней учёткой, возьмите другое.

## 5. Вариант B: за nginx (рекомендуется)

nginx принимает HTTPS на 443 и проксирует в контейнер. Порты контейнера открыты только на 127.0.0.1 хоста.

### 5.1. Контейнер

```bash
docker run -d --name portal-proxmox-ui --restart unless-stopped \
  -p 127.0.0.1:5000:5000 -p 127.0.0.1:5001:5001 -p 127.0.0.1:5002:5002 \
  -e PEGAPROX_BEHIND_PROXY=true \
  -e PEGAPROX_HOST=0.0.0.0 \
  -e PEGAPROX_TRUSTED_PROXIES=172.16.0.0/12 \
  -e PEGAPROX_ALLOWED_ORIGINS=https://portal.example.com \
  -v portal-config:/app/config -v portal-logs:/app/logs \
  "$IMAGE"
```

Что значат переменные:

| Переменная | Зачем |
|---|---|
| `PEGAPROX_BEHIND_PROXY=true` | TLS снимает nginx, приложение говорит HTTP. Консоли VNC и SSH идут через тот же порт 443, nginx разводит их по пути. |
| `PEGAPROX_HOST=0.0.0.0` | В режиме прокси приложение по умолчанию слушает только 127.0.0.1 контейнера, и Docker до него не достучится. |
| `PEGAPROX_TRUSTED_PROXIES` | Откуда принимать `X-Forwarded-For` и `X-Forwarded-Proto`. Запросы nginx приходят в контейнер с адреса шлюза сети Docker (172.17.0.1 для сети по умолчанию), он входит в `172.16.0.0/12`. Можно указать точнее: `docker network inspect bridge` покажет подсеть. |
| `PEGAPROX_ALLOWED_ORIGINS` | Адрес, который люди открывают в браузере, через запятую, если их несколько. |
| `PEGAPROX_WEBAUTHN_RP_ID` | Необязательно, для одного инстанса не нужно. Имя хоста, к которому привязываются ключи безопасности (WebAuthn), например `portal.example.com`. Без неё ключ привязан к имени, по которому открыли конкретный экземпляр. Для HA-группы обязательна, см. раздел 10. |

Тот же запуск в виде compose лежит в [docker-compose.yml](../docker-compose.yml): поправьте `PEGAPROX_ALLOWED_ORIGINS`, затем
```bash
PORTAL_IMAGE="$IMAGE" docker compose up -d
```

### 5.2. nginx

1. Скопируйте [examples/nginx.conf](../examples/nginx.conf) в `/etc/nginx/sites-available/portal-proxmox-ui` (на RHEL-подобных системах в `/etc/nginx/conf.d/portal-proxmox-ui.conf`).
2. Поменяйте `server_name`, `ssl_certificate` и `ssl_certificate_key` на свои.
3. Включите сайт (Debian/Ubuntu): `ln -s /etc/nginx/sites-available/portal-proxmox-ui /etc/nginx/sites-enabled/`.
4. Проверьте и перечитайте конфигурацию:
   ```bash
   nginx -t && systemctl reload nginx
   ```

В конфиге важны три места: `location /` с заголовками `Upgrade`/`Connection` (WebSocket живых обновлений), `location /api/sse/` без буферизации, и два `location` для консолей (`vncwebsocket` в 5001, `shellws|termwebsocket` в 5002). Без них не откроются консоль ВМ и SSH.

## 6. Внутренний CA

Если API Proxmox VE, LDAP или другие серверы подписаны корпоративным CA, приложение должно ему доверять.

**Никогда не задавайте `REQUESTS_CA_BUNDLE`** (и `SSL_CERT_FILE`) в окружении контейнера. Эта переменная подменяет проверку сертификатов для всех запросов разом, включая подключения к кластерам с собственными сертификатами, и кластеры перестают подключаться.

Правильно: смонтировать поверх встроенного списка CA (certifi) файл, где к нему дописаны ваши сертификаты.

1. Достаньте встроенный список из того же образа, который запускаете:
   ```bash
   mkdir -p /etc/portal-proxmox-ui
   docker run --rm --entrypoint cat "$IMAGE" \
     /usr/local/lib/python3.12/site-packages/certifi/cacert.pem > /etc/portal-proxmox-ui/ca-bundle.pem
   ```
2. Допишите в конец цепочку вашего CA в PEM (корневой и промежуточные), каждый сертификат без лишних строк вокруг:
   ```bash
   cat /path/to/corp-root.pem /path/to/corp-intermediate.pem >> /etc/portal-proxmox-ui/ca-bundle.pem
   ```
3. Проверьте, что сертификатов стало больше на число добавленных:
   ```bash
   grep -c 'BEGIN CERTIFICATE' /etc/portal-proxmox-ui/ca-bundle.pem
   ```
4. Добавьте к `docker run` (или раскомментируйте строку в `docker-compose.yml`) и пересоздайте контейнер:
   ```bash
   -v /etc/portal-proxmox-ui/ca-bundle.pem:/usr/local/lib/python3.12/site-packages/certifi/cacert.pem:ro
   ```

После обновления образа повторите шаги 1–3: в новом образе может быть новый список certifi. Сам файл меняйте через `cp` поверх существующего (тот же inode), а не через `mv`, иначе смонтированный в контейнер файл останется старым; затем `docker restart portal-proxmox-ui`.

## 7. Проверка после запуска

1. Контейнер здоров:
   ```bash
   docker ps --filter name=portal-proxmox-ui --format '{{.Status}}'   # (healthy)
   curl -fsS https://portal.example.com/api/health                    # вариант B
   ```
2. Страница входа открывается, язык русский, внизу строка `PegaProx · © 2025-2026 PegaProx Team · AGPL-3.0 · Source` (её требует лицензия, см. README).
3. Ссылка «Source» скачивает `portal-proxmox-ui-source.tar.gz`.
4. Логи без ошибок:
   ```bash
   docker logs --tail 100 portal-proxmox-ui
   ```
5. После подключения кластера: открываются список ВМ, консоль ВМ (VNC) и SSH-консоль ноды.

## 8. Бэкап

Остановка не нужна, но для согласованной копии лучше остановить контейнер на время копирования.

```bash
docker stop portal-proxmox-ui
docker run --rm -v portal-config:/from:ro -v /root:/to alpine \
  tar -C /from -czf /to/portal-config-$(date +%F-%H%M).tar.gz .
docker start portal-proxmox-ui
```

Архив содержит ключ шифрования базы: храните его как секрет.

## 9. Переход с PegaProx

Portal Proxmox UI читает каталог конфигурации PegaProx 1.5.x как есть.

1. Сделайте бэкап каталога конфигурации старой установки (раздел 8, или `tar` каталога, если он смонтирован с хоста, например `/opt/pegaprox/config`).
2. Запишите текущую команду запуска: `docker inspect pegaprox` (порты, тома, переменные).
3. Остановите старый контейнер: `docker stop pegaprox`.
4. Запустите Portal Proxmox UI с тем же томом или каталогом на `/app/config`, теми же портами и переменными (раздел 4 или 5), заменив только образ.
5. Пройдите проверку из раздела 7.
6. Старый контейнер удаляйте (`docker rm pegaprox`) только после того, как всё проверено.

Учтите: функции, которых в Portal Proxmox UI нет (контейнеры LXC, VMware, федерация, плагины и др.), просто пропадут из интерфейса, их настройки в базе останутся нетронутыми. Если инстанс состоял в федерации PegaProx, учётные записи, пришедшие с других её участников, войти не смогут, а кластеры, которыми владела федерация, в Portal Proxmox UI не появятся.

## 10. HA-группа

Несколько инстансов объединяются в группу на вкладке настроек «Высокая доступность»: один экземпляр активный (лидер), остальные резервные.

1. Поднимите все инстансы по разделам 4–7, каждый со своим томом конфигурации. Версия образа у всех одинаковая.
2. Сделайте бэкап конфигурации каждого (раздел 8) до сопряжения.
3. На будущем лидере: «Сделать этот экземпляр активным» → «Создать код сопряжения». Код одноразовый и живёт ограниченное время.
4. На каждом резервном: «Подключить этот экземпляр как резервный», вставьте код и укажите собственный адрес этого экземпляра по `https://`, по которому до него достают остальные участники.
5. Ключи безопасности (WebAuthn). Браузер привязывает ключ к имени хоста. Если балансировщик отправляет людей на разные экземпляры под одним общим адресом, задайте на **каждом** участнике одинаковую переменную `PEGAPROX_WEBAUTHN_RP_ID` с этим общим именем (без `https://`, без порта, например `-e PEGAPROX_WEBAUTHN_RP_ID=portal.example.com`) и пересоздайте контейнеры. Тогда ключ, зарегистрированный через любой экземпляр, работает на всех, а регистрация на резервном уходит на лидера. Проверка на хосте каждого участника (вариант B, контейнер слушает 127.0.0.1:5000; в варианте A замените на `curl -sk -H 'Host: portal.example.com' https://127.0.0.1:5000/api/webauthn/available`):
   ```bash
   curl -s -H 'Host: portal.example.com' http://127.0.0.1:5000/api/webauthn/available
   ```
   В ответе должно быть `"rp_id": "portal.example.com"` и `"host_usable": true`. Ключи, зарегистрированные раньше под другим именем хоста, после этого не подходят: их нужно удалить в профиле и зарегистрировать заново.
6. Для автоматического переключения нужен третий голос, свидетель, на отдельном хосте. Как его поставить: [docs/ha-witness.md](ha-witness.md). Строка для Docker в «Добавить свидетеля» берёт образ `ghcr.io/ednersed/portal-proxmox-ui:<версия>`, поэтому на хосте свидетеля тоже нужен `docker login ghcr.io` (раздел 2).

## 11. Обновление

1. Прочитайте описание релиза.
2. Возьмите digest новой версии (раздел 2, шаг 3).
3. Сделайте бэкап конфигурации (раздел 8). Новая версия может обновить схему базы, и откат без бэкапа будет невозможен.
4. Скачайте образ заранее, чтобы простой был минимальным:
   ```bash
   docker pull "$NEW_IMAGE"
   ```
5. Если используете свой CA, пересоберите бандл из нового образа (раздел 6, шаги 1–3).
6. Пересоздайте контейнер той же командой, что в разделе 4 или 5, с новым образом:
   ```bash
   docker stop portal-proxmox-ui && docker rm portal-proxmox-ui
   docker run -d --name portal-proxmox-ui ... "$NEW_IMAGE"
   ```
   С compose: `PORTAL_IMAGE="$NEW_IMAGE" docker compose up -d`.
7. Пройдите проверку из раздела 7.
8. В HA-группе обновляйте по одному инстансу: сначала участники, лидер последним, с проверкой после каждого.

Встроенного самообновления в Portal Proxmox UI нет: версия меняется только заменой образа.

## 12. Откат

1. Остановите и удалите контейнер:
   ```bash
   docker stop portal-proxmox-ui && docker rm portal-proxmox-ui
   ```
2. Если новая версия успела поменять базу, верните бэкап, сделанный перед обновлением:
   ```bash
   docker run --rm -v portal-config:/to alpine sh -c 'rm -rf /to/* /to/.[!.]* 2>/dev/null; true'
   docker run --rm -v portal-config:/to -v /root:/from:ro alpine \
     tar -C /to -xzf /from/portal-config-<дата>.tar.gz
   ```
3. Запустите прежний образ той же командой (раздел 4 или 5) с прежним digest.
4. Пройдите проверку из раздела 7.

## 13. Порты

| Порт | Что | Кто ходит |
|---|---|---|
| 5000 | веб-интерфейс и API | браузеры (вариант A) или nginx (вариант B) |
| 5001 | консоль VNC (WebSocket) | то же |
| 5002 | консоль SSH (WebSocket) | то же |
| 5005 | свидетель HA (на хосте свидетеля) | участники HA-группы |
| 443 | nginx (вариант B) | браузеры |

<p align="center">
  <img src="images/portal-logo.svg" alt="Portal Proxmox UI" width="120"/>
</p>

<h1 align="center">Portal Proxmox UI</h1>

<p align="center">Веб-консоль для кластеров Proxmox VE и виртуальных машин: один простой интерфейс в стиле облачной консоли, русский и английский языки.</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-1.5.1-blue" alt="Version"/>
</p>

---

## Что это

Portal Proxmox UI управляет несколькими кластерами Proxmox VE из одного окна: ноды, ВМ, консоль, снапшоты, бэкапы, хранилища, SDN, HA, алерты, расписания. Вход через LDAP с WebAuthn/TOTP, права через роли. Несколько инстансов собираются в HA-группу.

Это модифицированная версия [PegaProx](https://github.com/PegaProx/project-pegaprox) v1.5.1. Отличия от апстрима:

- только Proxmox VE и ВМ: контейнеры LXC/OCI и функции, не нужные для нашей работы, убраны и из интерфейса, и из API;
- один интерфейс: облачная консоль (layout `cloud`), остальные варианты убраны;
- языки: русский (по умолчанию) и английский;
- исправления безопасности;
- свой бренд, иконка и образ.

## Лицензия

AGPL-3.0, как и у апстрима. Читайте [LICENSE](LICENSE) и [NOTICE](NOTICE).

По дополнительному условию AGPL §7(b) из NOTICE интерфейс обязан показывать строку
`PegaProx · (C) 2025-2026 PegaProx Team · AGPL-3.0 · Source` (логин, первичная настройка, боковая панель, футер, окно консоли)
и полный блок в «Настройки → О программе». Не удаляйте и не меняйте их: это нарушение лицензии. Тесты `tests/test_legal_notice.py` это проверяют.

По AGPL §13 пользователи инстанса должны иметь доступ к исходникам именно этой сборки. Образ несёт их в себе: ссылка «Source» в интерфейсе отдаёт `/source.tar.gz`, полный контекст сборки образа.

## Образ

`ghcr.io/ednersed/portal-proxmox-ui`

| Тег | Откуда |
|---|---|
| `X.Y.Z`, `latest` | git-тег `vX.Y.Z` |
| `edge`, `sha-<short>` | каждый коммит в `main` |

В проде пиньте образ по digest (`…@sha256:…`), его печатает job «Docker image» в сводке.

## Раскатка

Пошагово: [docs/deploy.md](docs/deploy.md) (Docker, nginx, внутренний CA, HA-группа, обновление и откат, переход с PegaProx).

## Разработка

Требования для запуска без контейнера:

- Python 3.10 to 3.13 (3.12 recommended, в образе 3.12)

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt pytest-xdist
.venv/bin/python -m pytest tests/ -q -n auto

# фронтенд: исходники в web/src/*.js, после правок пересобрать
bash web/Dev/build.sh        # пишет web/index.html и web/i18n/ru.json, их коммитим
```

CI проверяет, что `web/index.html` и `web/i18n/` совпадают с результатом сборки из `web/src`.

Проверки уязвимостей:

- `pip-audit` проверяет Python-пакеты свежей установки на каждом PR и push (job `pip-audit` в `test.yml`).
- Trivy сканирует собранный образ до публикации (`docker.yml`). HIGH и CRITICAL уязвимость, для которой есть исправление, валит сборку, и образ не публикуется.
- Раз в неделю `security.yml` повторяет обе проверки для `main` и опубликованных образов `edge` и `latest`.
- Dependabot раз в неделю открывает PR с обновлениями pip-зависимостей, actions и базового образа (`.github/dependabot.yml`).

Trivy ставится бинарником из релиза с проверкой sha256, без стороннего action. Чтобы обновить, поменяйте `TRIVY_VERSION` и `TRIVY_SHA256` в `docker.yml` и `security.yml` (строка `Linux-64bit.tar.gz` из `trivy_<версия>_checksums.txt` нового релиза).

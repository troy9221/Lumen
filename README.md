# Lumen

Модульный Telegram-юзербот. Свой загрузчик модулей и слой совместимости с модулями **Hikka** и **Heroku**.

Официальная Hikka больше не поддерживается. Lumen — отдельный проект: другой runtime, те же привычные команды `.loadmod` / `.dlmod` и импорты `from .. import loader, utils`.

## Требования

- Python 3.10+
- `api_id` и `api_hash` с [my.telegram.org](https://my.telegram.org)

## Установка

```bash
git clone https://github.com/troy9221/Lumen.git
cd Lumen
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
python -m lumen
```

При первом запуске бот спросит API-ключи и способ входа (QR или номер телефона). Сессия и база пишутся в `data/`.

## Команды

| Команда | Что делает |
|---|---|
| `.help` | список модулей и команд |
| `.mods` | загруженные модули |
| `.ping` | задержка |
| `.info` | о юзерботе |
| `.setprefix` | сменить префикс |
| `.loadmod` / `.lm` / `.dlmod` | поставить модуль (файл, ссылка или реплай на `.py`) |
| `.unloadmod` / `.ulm` | выгрузить модуль |

Команды принимает только **исходящие** сообщения владельца аккаунта.

## Модули Hikka и Heroku

Положите `.py` в `data/modules/` или загрузите через `.loadmod`.

Работают типичные импорты:

```python
from hikkatl.tl.types import Message
from .. import loader, utils

@loader.tds
class Example(loader.Module):
    strings = {"name": "Example"}

    @loader.command()
    async def hello(self, message: Message):
        await utils.answer(message, "hi")
```

То же для `herokutl` / `heroku`. Пакеты `hikkatl` и `herokutl` резолвятся в Telethon, `hikka` / `heroku` — в загрузчик Lumen.

Не каждый сторонний модуль заведётся: нет полноценного inline-бота, Dragon/Pyro и eval/terminal в ядре нет специально.

## Лицензия

Код Lumen можно использовать свободно. Сторонние модули Hikka/Heroku остаются под своими лицензиями.

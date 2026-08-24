# Lumen

Модульный Telegram-юзербот. Свой загрузчик модулей и слой совместимости с модулями **Hikka**, **Heroku** и **Dragon/Pyrogram**.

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

Inline-бот создаётся через @BotFather автоматически. Можно задать токен заранее:

```
LUMEN_BOT_TOKEN=123456:ABC...
```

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
| `.e` / `.eval` | выполнить Python (только владелец) |
| `.terminal` | команда оболочки (только владелец) |
| `.terminate` | остановить процесс `.terminal` |

Команды принимает только **исходящие** сообщения владельца аккаунта. `.eval` и `.terminal` тоже только у владельца — это полноценный доступ к аккаунту и системе, не отдавайте сессию третьим лицам.

## Модули Hikka, Heroku и Dragon

Положите `.py` в `data/modules/` или загрузите через `.loadmod`.

Работают типичные импорты Hikka/Heroku:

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

Dragon/Pyrogram-модули с `@Client.on_message` подхватываются отдельно. Пакеты `hikkatl` / `herokutl` резолвятся в Telethon, `hikka` / `heroku` — в загрузчик Lumen, `hikkapyro` — в Pyrogram.

При `.loadmod` / `.dlmod` и при старте Lumen читает `# requires:` в файле модуля, ставит недостающие пакеты в **тот же Python**, которым запущен юзербот (`python -m pip install …`), и проверяет, что они импортируются. Уже стоящие пакеты не трогает. Системные вещи вроде `ffmpeg` pip не ставит.

Inline-формы (`self.inline.form`, кнопки, gallery) идут через aiogram-бота.

## Лицензия

Код Lumen можно использовать свободно. Сторонние модули Hikka/Heroku/Dragon остаются под своими лицензиями.

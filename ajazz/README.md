# Виджет батареи AJAZZ

Для AJAZZ AJ179 NL. Нужны Noctalia с поддержкой формата plugin.toml, Python 3 и доступ пользователя к мыши.

## Подключение

1. Из корня репозитория запусти `bash install.sh`. Установщик подключит скрипты в `~/.local/share/dotfiles-ajazz` и плагин в `~/.local/share/noctalia/plugins/ajazz-battery`. При замене существующего файла или ссылки создаётся резервная копия.
2. Запусти Noctalia в своей графической сессии.
3. Включи плагин командой `noctalia msg plugins enable local/ajazz-battery`.
4. В настройках панели Noctalia добавь виджет AJAZZ Mouse Battery в нужную секцию панели.

## Проверка

```bash
noctalia plugins lint ~/.local/share/noctalia/plugins/ajazz-battery
python3 ~/.local/share/dotfiles-ajazz/ajazz_status.py --json
noctalia msg plugins list
```

Если показывается `--`, проверь подключение мыши и доступность устройства для текущего пользователя. Команда Python выведет состояние или сообщение об ошибке. Виджет рассчитан на совместимые модели AJAZZ.

Файлы плагина находятся в `.config/noctalia/plugins/ajazz-battery/`. Оба Python-файла должны оставаться рядом.

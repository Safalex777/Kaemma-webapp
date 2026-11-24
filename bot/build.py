"""Собирает index.html из app-src.html: вставляет набор иконок Phosphor из sprite.txt.
Запуск: python bot/build.py. Работает и на Маке, и на Windows (кодировка и переводы строк заданы явно)."""
import pathlib
d = pathlib.Path(__file__).parent
src = (d / 'app-src.html').read_text(encoding='utf-8')
with open(d / 'index.html', 'w', encoding='utf-8', newline='\n') as f:
    f.write(src.replace('<!--SPRITE-->', (d / 'sprite.txt').read_text(encoding='utf-8')))
print('index.html собран')

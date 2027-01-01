import argparse
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(prog="almanca", description="Günlük Almanca dersi")
    parser.add_argument("--hatirlat", action="store_true",
                        help="bugünün dersi bitmediyse bildirim gönder (timer bunu kullanır)")
    parser.add_argument("--simdi", action="store_true",
                        help="--hatirlat ile: seçilen saat gelmemiş olsa da gönder")
    parser.add_argument("--hatirlatma", nargs="?", const="kayitli", metavar="SAAT",
                        help="günlük saati ayarla (ör. 19:00), 'kapat' ile kapat; "
                             "değer verilmezse kayıtlı ayarı yeniden kur")
    options = parser.parse_args()

    if options.hatirlat:
        from .reminder import remind
        return remind(options.simdi)
    if options.hatirlatma:
        return set_reminder(options.hatirlatma)
    from .app import App
    return App().run(sys.argv[:1])


def set_reminder(value):
    from . import paths, reminder
    from .store import Store
    paths.prepare()
    store = Store(paths.db_file())
    on, at = reminder.saved(store)
    if value == "kapat":
        on = False
    elif value != "kayitli":
        try:
            on, at = True, reminder.read_time(value)
        except ValueError:
            print("Saat 19:00 biçiminde olmalı.", file=sys.stderr)
            return 2
    try:
        reminder.schedule(store, on, at)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Hatırlatma ayarlanamadı: {error}", file=sys.stderr)
        return 1
    print(f"Hatırlatma: her gün {at}" if on else "Hatırlatma kapalı")
    return 0


if __name__ == "__main__":
    sys.exit(main())

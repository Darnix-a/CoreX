"""Interactive terminal games and visual toys."""

from pathlib import Path
from typing import List
from typing import Optional
import random
import shutil
import subprocess
import sys
import time

from .platform_utils import uptime_seconds
from .settings import VERSION

def builtin_clock():
    def _clock_tui(stdscr):
        import curses
        curses.curs_set(0)
        stdscr.nodelay(True)
        curses.start_color()
        curses.use_default_colors()

        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_YELLOW, -1)
        curses.init_pair(4, curses.COLOR_MAGENTA, -1)
        curses.init_pair(5, curses.COLOR_RED, -1)
        curses.init_pair(6, curses.COLOR_BLUE, -1)

        DIGITS = {
            "0": [" ▄████▄ ", "██    ██", "██    ██", "██    ██", " ▀████▀ "],
            "1": ["   ██   ", " ▄▄██   ", "   ██   ", "   ██   ", " ▀▀██▀▀ "],
            "2": [" ▄████▄ ", "      ██", " ▄████▀ ", "██      ", "████████"],
            "3": [" ▄████▄ ", "      ██", "  ▄███▄ ", "      ██", " ▀████▀ "],
            "4": ["██    ██", "██    ██", "████████", "      ██", "      ██"],
            "5": ["████████", "██      ", "██████▄ ", "      ██", "██████▀ "],
            "6": [" ▄████▄ ", "██      ", "██████▄ ", "██    ██", " ▀████▀ "],
            "7": ["████████", "     ▄█▀", "    ▄█▀ ", "   ▄█▀  ", "  ▄█▀   "],
            "8": [" ▄████▄ ", "██    ██", " ▄████▄ ", "██    ██", " ▀████▀ "],
            "9": [" ▄████▄ ", "██    ██", " ▀██████", "      ██", " ▀████▀ "],
            ":": ["   ", " █ ", "   ", " █ ", "   "],
            " ": ["  ", "  ", "  ", "  ", "  "],
            "A": [" ▄████▄ ", "██    ██", "████████", "██    ██", "██    ██"],
            "P": ["██████▄ ", "██    ██", "██████▀ ", "██      ", "██      "],
            "M": ["██    ██", "███  ███", "██ ██ ██", "██    ██", "██    ██"],
        }

        color_idx = 1
        is_24h = True

        uptime_str = ""
        try:
            up_sec = uptime_seconds()
            if up_sec is None:
                raise ValueError("Uptime unavailable")
            hrs, rem = divmod(int(up_sec), 3600)
            mins, _ = divmod(rem, 60)
            days, hrs = divmod(hrs, 24)
            uptime_str = f"System Uptime: {days}d {hrs}h {mins}m" if days > 0 else f"System Uptime: {hrs}h {mins}m"
        except Exception:
            uptime_str = "System Uptime: Active"

        while True:
            key = stdscr.getch()
            if key in (ord('q'), ord('Q'), 27):
                break
            elif key in (ord('c'), ord('C')):
                color_idx = (color_idx % 6) + 1
            elif key in (ord('t'), ord('T')):
                is_24h = not is_24h

            now = time.localtime()
            fmt = "%H:%M:%S" if is_24h else "%I:%M:%S %p"
            t_str = time.strftime(fmt, now)
            date_str = time.strftime("%A, %B %d, %Y", now)

            big_lines = ["", "", "", "", ""]
            for ch in t_str:
                art = DIGITS.get(ch, DIGITS[" "])
                for row in range(5):
                    big_lines[row] += art[row] + " "

            max_y, max_x = stdscr.getmaxyx()
            stdscr.erase()

            clock_w = len(big_lines[0].rstrip())
            box_w = min(max_x - 4, max(clock_w + 8, 68))
            box_h = 13

            start_y = max(1, (max_y - box_h) // 2)
            start_x = max(0, (max_x - box_w) // 2)

            title = " COREX WORKSTATION CLOCK "
            border_top = "╭─" + title + "─" * max(0, box_w - len(title) - 3) + "╮"
            border_bot = "╰" + "─" * max(0, box_w - 2) + "╯"

            try:
                stdscr.addstr(start_y, start_x, border_top[:max_x - start_x - 1], curses.color_pair(color_idx) | curses.A_BOLD)
                for i in range(1, box_h - 1):
                    stdscr.addstr(start_y + i, start_x, "│", curses.color_pair(color_idx))
                    if start_x + box_w - 1 < max_x:
                        stdscr.addstr(start_y + i, start_x + box_w - 1, "│", curses.color_pair(color_idx))
                stdscr.addstr(start_y + box_h - 1, start_x, border_bot[:max_x - start_x - 1], curses.color_pair(color_idx) | curses.A_BOLD)
            except curses.error:
                pass

            digit_start_x = start_x + max(2, (box_w - clock_w) // 2)
            for row in range(5):
                line = big_lines[row].rstrip()
                try:
                    stdscr.addstr(start_y + 2 + row, digit_start_x, line[:box_w - 4], curses.color_pair(color_idx) | curses.A_BOLD)
                except curses.error:
                    pass

            d_x = start_x + max(1, (box_w - len(date_str)) // 2)
            u_x = start_x + max(1, (box_w - len(uptime_str)) // 2)
            try:
                stdscr.addstr(start_y + 8, d_x, date_str[:box_w - 4], curses.A_BOLD)
                stdscr.addstr(start_y + 9, u_x, uptime_str[:box_w - 4], curses.A_DIM)
            except curses.error:
                pass

            ctrl = "[C] Cycle Color  │  [T] 12/24h Toggle  │  [Q] Quit"
            c_x = start_x + max(1, (box_w - len(ctrl)) // 2)
            try:
                stdscr.addstr(start_y + 11, c_x, ctrl[:box_w - 4], curses.color_pair(color_idx) | curses.A_DIM)
            except curses.error:
                pass

            stdscr.refresh()
            time.sleep(0.1)

    import curses
    curses.wrapper(_clock_tui)


def builtin_matrix(extra_args: Optional[List[str]] = None):
    if shutil.which("cmatrix") and extra_args and "-c" in extra_args:
        subprocess.run(["cmatrix"])
        return

    def _matrix_tui(stdscr):
        import curses, random
        curses.curs_set(0)
        stdscr.nodelay(True)
        curses.start_color()
        curses.use_default_colors()

        curses.init_pair(1, curses.COLOR_WHITE, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_CYAN, -1)
        curses.init_pair(4, curses.COLOR_MAGENTA, -1)
        curses.init_pair(5, curses.COLOR_RED, -1)
        curses.init_pair(6, curses.COLOR_YELLOW, -1)

        GLYPHS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!@#$%^&*()_+-=<>?/:;~"

        color_mode = 2
        max_y, max_x = stdscr.getmaxyx()

        cols = []
        for x in range(max_x):
            cols.append({
                'y': random.randint(-max_y, 0),
                'speed': random.choice([1, 1, 2]),
                'len': random.randint(5, max(8, max_y - 2)),
                'step': 0,
            })

        while True:
            key = stdscr.getch()
            if key in (ord('q'), ord('Q'), 27):
                break
            elif key in (ord('c'), ord('C')):
                color_mode = (color_mode % 6) + 1
                if color_mode == 1:
                    color_mode = 2
            elif key == ord(' '):
                while True:
                    p_key = stdscr.getch()
                    if p_key in (ord(' '), ord('q'), ord('Q'), 27):
                        break
                    time.sleep(0.05)
                if p_key in (ord('q'), ord('Q'), 27):
                    break

            new_y, new_x = stdscr.getmaxyx()
            if new_y != max_y or new_x != max_x:
                max_y, max_x = new_y, new_x
                cols = [{'y': random.randint(-max_y, 0), 'speed': random.choice([1, 1, 2]), 'len': random.randint(5, max_y), 'step': 0} for _ in range(max_x)]
                stdscr.clear()

            for x, col in enumerate(cols):
                if x >= max_x:
                    break
                col['step'] += 1
                if col['step'] % col['speed'] != 0:
                    continue

                col['y'] += 1
                lead_y = col['y']

                if 0 <= lead_y < max_y:
                    char = random.choice(GLYPHS)
                    try:
                        stdscr.addstr(lead_y, x, char, curses.color_pair(1) | curses.A_BOLD)
                    except curses.error:
                        pass

                trail_y = lead_y - 1
                if 0 <= trail_y < max_y:
                    char = random.choice(GLYPHS)
                    try:
                        stdscr.addstr(trail_y, x, char, curses.color_pair(color_mode) | curses.A_BOLD)
                    except curses.error:
                        pass

                fade_y = lead_y - 3
                if 0 <= fade_y < max_y:
                    char = random.choice(GLYPHS)
                    try:
                        stdscr.addstr(fade_y, x, char, curses.color_pair(color_mode) | curses.A_DIM)
                    except curses.error:
                        pass

                clear_y = lead_y - col['len']
                if 0 <= clear_y < max_y:
                    try:
                        stdscr.addstr(clear_y, x, " ")
                    except curses.error:
                        pass

                if clear_y >= max_y:
                    col['y'] = random.randint(-15, 0)
                    col['speed'] = random.choice([1, 1, 2])
                    col['len'] = random.randint(6, max(8, max_y - 2))

            stdscr.refresh()
            time.sleep(0.04)

    import curses
    curses.wrapper(_matrix_tui)


def builtin_snake():
    def _snake_game(stdscr):
        import curses, random
        curses.curs_set(0)
        stdscr.nodelay(True)
        curses.start_color()
        curses.use_default_colors()

        curses.init_pair(1, curses.COLOR_GREEN, -1)
        curses.init_pair(2, curses.COLOR_RED, -1)
        curses.init_pair(3, curses.COLOR_YELLOW, -1)
        curses.init_pair(4, curses.COLOR_CYAN, -1)
        curses.init_pair(5, curses.COLOR_WHITE, -1)

        high_score_file = Path.home() / ".local" / "share" / "corex" / "snake_highscore.txt"
        high_score = 0
        if high_score_file.exists():
            try:
                high_score = int(high_score_file.read_text().strip())
            except Exception:
                pass

        while True:
            max_y, max_x = stdscr.getmaxyx()
            h, w = 20, 44
            if max_y < h + 4 or max_x < w + 4:
                stdscr.erase()
                stdscr.addstr(1, 1, "Terminal too small for Snake! Please resize window.", curses.A_BOLD)
                stdscr.refresh()
                time.sleep(1)
                return

            start_y = (max_y - h) // 2
            start_x = (max_x - w) // 2

            snake = [[h // 2, w // 2], [h // 2, w // 2 - 1], [h // 2, w // 2 - 2]]
            direction = curses.KEY_RIGHT
            score = 0
            speed = 0.10

            def spawn_food():
                while True:
                    fy = random.randint(1, h - 2)
                    fx = random.randint(1, w - 2)
                    if [fy, fx] not in snake:
                        return [fy, fx]

            food = spawn_food()
            paused = False

            while True:
                key = stdscr.getch()
                if key in (ord('q'), ord('Q'), 27):
                    return
                elif key in (ord('p'), ord('P'), ord(' ')):
                    paused = not paused

                if not paused:
                    if key in (curses.KEY_UP, ord('w'), ord('W')) and direction != curses.KEY_DOWN:
                        direction = curses.KEY_UP
                    elif key in (curses.KEY_DOWN, ord('s'), ord('S')) and direction != curses.KEY_UP:
                        direction = curses.KEY_DOWN
                    elif key in (curses.KEY_LEFT, ord('a'), ord('A')) and direction != curses.KEY_RIGHT:
                        direction = curses.KEY_LEFT
                    elif key in (curses.KEY_RIGHT, ord('d'), ord('D')) and direction != curses.KEY_LEFT:
                        direction = curses.KEY_RIGHT

                    head = [snake[0][0], snake[0][1]]
                    if direction == curses.KEY_UP:
                        head[0] -= 1
                    elif direction == curses.KEY_DOWN:
                        head[0] += 1
                    elif direction == curses.KEY_LEFT:
                        head[1] -= 1
                    elif direction == curses.KEY_RIGHT:
                        head[1] += 1

                    if head[0] <= 0 or head[0] >= h - 1 or head[1] <= 0 or head[1] >= w - 1:
                        break
                    if head in snake:
                        break

                    snake.insert(0, head)
                    if head == food:
                        score += 10
                        if score > high_score:
                            high_score = score
                            try:
                                high_score_file.parent.mkdir(parents=True, exist_ok=True)
                                high_score_file.write_text(str(high_score))
                            except Exception:
                                pass
                        speed = max(0.04, speed * 0.97)
                        food = spawn_food()
                    else:
                        snake.pop()

                stdscr.erase()
                for y in range(h):
                    for x in range(w):
                        if y == 0 or y == h - 1 or x == 0 or x == w - 1:
                            try:
                                stdscr.addstr(start_y + y, start_x + x, "█", curses.color_pair(4))
                            except curses.error:
                                pass

                hud = f" SCORE: {score}  │  HIGH: {high_score}  │  [P] Pause  │  [Q] Quit "
                try:
                    stdscr.addstr(start_y, start_x + max(1, (w - len(hud)) // 2), hud, curses.color_pair(4) | curses.A_BOLD)
                except curses.error:
                    pass

                try:
                    stdscr.addstr(start_y + food[0], start_x + food[1], "★", curses.color_pair(2) | curses.A_BOLD)
                except curses.error:
                    pass

                for i, seg in enumerate(snake):
                    try:
                        if i == 0:
                            stdscr.addstr(start_y + seg[0], start_x + seg[1], "◆", curses.color_pair(5) | curses.A_BOLD)
                        else:
                            stdscr.addstr(start_y + seg[0], start_x + seg[1], "■", curses.color_pair(1))
                    except curses.error:
                        pass

                if paused:
                    msg = " ⏸ PAUSED "
                    try:
                        stdscr.addstr(start_y + h // 2, start_x + (w - len(msg)) // 2, msg, curses.color_pair(3) | curses.A_REVERSE)
                    except curses.error:
                        pass

                stdscr.refresh()
                time.sleep(speed)

            over_box = [
                "╔═══════════════════════════╗",
                "║        GAME OVER!         ║",
                f"║  Final Score: {score:<11} ║",
                f"║  High Score:  {high_score:<11} ║",
                "║  [R] Restart   [Q] Quit   ║",
                "╚═══════════════════════════╝"
            ]
            stdscr.nodelay(False)
            oy = start_y + (h - len(over_box)) // 2
            ox = start_x + (w - len(over_box[0])) // 2
            for i, line in enumerate(over_box):
                try:
                    stdscr.addstr(oy + i, ox, line, curses.color_pair(2 if i == 1 else 4) | curses.A_BOLD)
                except curses.error:
                    pass
            stdscr.refresh()

            while True:
                k = stdscr.getch()
                if k in (ord('r'), ord('R'), 10, 13):
                    stdscr.nodelay(True)
                    break
                elif k in (ord('q'), ord('Q'), 27):
                    return

    import curses
    curses.wrapper(_snake_game)


TYPING_SNIPPETS = [
    "The Linux philosophy is 'Laugh in the face of danger'. Oops. Wrong One. 'Do it yourself'. Yes, that's it.",
    "Good code is its own best documentation. As you're about to add a comment, ask yourself how to make it obvious.",
    "There are 10 types of people in the world: those who understand binary, and those who do not.",
    "Any fool can write code that a computer can understand. Good programmers write code that humans can understand.",
    "Simplicity is prerequisite for reliability. Complex systems always break in complex and surprising ways.",
    "First, solve the problem. Then, write the code. Premature optimization is the root of all software evil.",
    "Programs must be written for people to read, and only incidentally for machines to execute efficiently.",
    "Unix was not designed to stop its users from doing stupid things, as that would also stop them from doing clever things.",
    "Give a man a program, frustrate him for a day. Teach a man to program, frustrate him for a lifetime.",
    "Talk is cheap. Show me the code. The quieter you become, the more you are able to hear in the terminal."
]


def builtin_type_test():
    def _type_test_tui(stdscr):
        import curses, random
        curses.curs_set(1)
        stdscr.nodelay(False)
        curses.start_color()
        curses.use_default_colors()

        curses.init_pair(1, curses.COLOR_GREEN, -1)
        curses.init_pair(2, curses.COLOR_RED, -1)
        curses.init_pair(3, curses.COLOR_CYAN, -1)
        curses.init_pair(4, curses.COLOR_YELLOW, -1)

        while True:
            target_text = random.choice(TYPING_SNIPPETS)
            typed = []
            start_time = None

            while True:
                stdscr.erase()
                max_y, max_x = stdscr.getmaxyx()
                now = time.time()
                elapsed = (now - start_time) if start_time else 0
                mins = elapsed / 60.0

                correct_count = sum(1 for i, c in enumerate(typed) if i < len(target_text) and c == target_text[i])
                wpm = int((correct_count / 5.0) / mins) if mins > 0.01 else 0
                acc = int((correct_count / len(typed) * 100)) if typed else 100

                try:
                    stdscr.addstr(1, 2, "╭─ COREX TERMINAL TYPING SPEED TEST ────────────────────────────────╮", curses.color_pair(3))
                    stats_str = f" WPM: {wpm:<3}  │  Accuracy: {acc:>3}%  │  Time: {int(elapsed)}s  │  [ESC] Exit"
                    stdscr.addstr(2, 4, stats_str, curses.color_pair(4) | curses.A_BOLD)
                    stdscr.addstr(3, 2, "╰───────────────────────────────────────────────────────────────────╯", curses.color_pair(3))
                except curses.error:
                    pass

                text_y = 5
                text_x = 4
                curr_x = text_x
                curr_y = text_y

                for i, ch in enumerate(target_text):
                    if i < len(typed):
                        if typed[i] == ch:
                            attr = curses.color_pair(1) | curses.A_BOLD
                        else:
                            attr = curses.color_pair(2) | curses.A_BOLD | curses.A_REVERSE
                    else:
                        attr = curses.A_DIM

                    if curr_x >= max_x - 6:
                        curr_y += 1
                        curr_x = text_x

                    try:
                        stdscr.addstr(curr_y, curr_x, ch, attr)
                    except curses.error:
                        pass
                    curr_x += 1

                cy = text_y
                cx = text_x
                for i in range(len(typed)):
                    if cx >= max_x - 6:
                        cy += 1
                        cx = text_x
                    cx += 1
                try:
                    stdscr.move(cy, cx)
                except curses.error:
                    pass

                stdscr.refresh()

                if len(typed) >= len(target_text):
                    break

                ch = stdscr.getch()
                if start_time is None:
                    start_time = time.time()

                if ch in (27,):
                    return
                elif ch in (curses.KEY_BACKSPACE, 127, 8):
                    if typed:
                        typed.pop()
                elif 32 <= ch <= 126:
                    typed.append(chr(ch))

            curses.curs_set(0)
            final_mins = max(elapsed / 60.0, 0.01)
            final_wpm = int((correct_count / 5.0) / final_mins)
            final_acc = int((correct_count / len(typed) * 100)) if typed else 100

            rank = "Code Ninja" if final_wpm > 80 else ("Touch Typist" if final_wpm > 55 else ("Speed Coder" if final_wpm > 35 else "Script Kiddie"))

            res_y = curr_y + 3
            try:
                stdscr.addstr(res_y, 2, "╭─ TEST RESULTS ────────────────────────────────────────────────────╮", curses.color_pair(1) | curses.A_BOLD)
                stdscr.addstr(res_y + 1, 4, f"Speed: {final_wpm} WPM   │   Accuracy: {final_acc}%   │   Rank: {rank}", curses.color_pair(4) | curses.A_BOLD)
                stdscr.addstr(res_y + 2, 4, "Press [Enter] to try another text or [ESC] / [Q] to quit.", curses.A_DIM)
                stdscr.addstr(res_y + 3, 2, "╰───────────────────────────────────────────────────────────────────╯", curses.color_pair(1) | curses.A_BOLD)
                stdscr.refresh()
            except curses.error:
                pass

            while True:
                k = stdscr.getch()
                if k in (10, 13, ord(' ')):
                    curses.curs_set(1)
                    break
                elif k in (ord('q'), ord('Q'), 27):
                    return

    import curses
    curses.wrapper(_type_test_tui)


def builtin_bonsai(extra_args: Optional[List[str]] = None):
    args = extra_args or []

    VARIETIES = {
        "sakura": {
            "name": "Sakura (Cherry Blossom)",
            "icon": "🌸",
            "title": "SAKURA ZEN GARDEN",
            "tag": "───[ ✿ COREX SAKURA ZEN GARDEN ✿ ]───",
            "leaf_colors": [
                "\033[38;2;245;194;231m",  # soft pink
                "\033[38;2;243;139;168m",  # rose
                "\033[38;2;255;240;245m",  # blossom white
                "\033[38;2;230;130;160m",  # deep magenta
            ],
            "leaf_glyphs": ["✿", "*", "•", "°", "❀"],
            "falling_glyphs": [".", "·", "°", "*"],
            "accent": "\033[38;2;245;194;231m",
        },
        "momiji": {
            "name": "Momiji (Autumn Maple)",
            "icon": "🍁",
            "title": "MOMIJI AUTUMN GARDEN",
            "tag": "───[ 🍁 COREX MOMIJI AUTUMN GARDEN 🍁 ]───",
            "leaf_colors": [
                "\033[38;2;245;140;50m",   # fiery amber
                "\033[38;2;235;80;80m",    # crimson red
                "\033[38;2;250;200;60m",   # golden yellow
                "\033[38;2;190;100;40m",   # rust
            ],
            "leaf_glyphs": ["🍁", "✦", "▲", "*", "&"],
            "falling_glyphs": ["·", "▲", "*", "."],
            "accent": "\033[38;2;245;140;50m",
        },
        "matsu": {
            "name": "Matsu (Black Pine / Evergreen)",
            "icon": "🌲",
            "title": "MATSU EVERGREEN BONSAI",
            "tag": "───[ 🌲 COREX MATSU EVERGREEN BONSAI 🌲 ]───",
            "leaf_colors": [
                "\033[38;2;50;150;80m",    # deep emerald
                "\033[38;2;90;190;120m",   # jade green
                "\033[38;2;30;100;55m",    # dark forest
                "\033[38;2;150;220;170m",  # mint needle
            ],
            "leaf_glyphs": ["▲", "*", "#", "x", "+"],
            "falling_glyphs": [".", "·", "^", "*"],
            "accent": "\033[38;2;90;190;120m",
        },
        "wisteria": {
            "name": "Wisteria (Fuji Lavender Vines)",
            "icon": "💜",
            "title": "WISTERIA VINE ARBOR",
            "tag": "───[ 💜 COREX WISTERIA VINE ARBOR 💜 ]───",
            "leaf_colors": [
                "\033[38;2;215;180;255m",  # soft lavender
                "\033[38;2;175;110;235m",  # royal violet
                "\033[38;2;203;166;247m",  # mauve
                "\033[38;2;137;180;250m",  # sky blue
            ],
            "leaf_glyphs": ["✿", "v", "§", "*", "°"],
            "falling_glyphs": [".", "·", "v", "o"],
            "accent": "\033[38;2;203;166;247m",
        },
        "fuyu": {
            "name": "Fuyu (Winter Frost / Snow Willow)",
            "icon": "❄️",
            "title": "FUYU WINTER FROST",
            "tag": "───[ ❄️ COREX FUYU WINTER FROST ❄️ ]───",
            "leaf_colors": [
                "\033[38;2;255;255;255m",  # crystal white
                "\033[38;2;148;226;213m",  # ice cyan
                "\033[38;2;137;220;250m",  # sky frost
                "\033[38;2;180;190;210m",  # cool slate
            ],
            "leaf_glyphs": ["❄", "❅", "✧", "*", "·"],
            "falling_glyphs": [".", "·", "*", "❄"],
            "accent": "\033[38;2;148;226;213m",
        },
    }

    DUR_PRESETS = [
        (0.0,    "Instant (0s)",       "0s"),
        (10.0,   "10s Demo",           "10s"),
        (600.0,  "10m Focus",          "10m"),
        (1800.0, "30m Ambient",        "30m"),
        (3600.0, "1h Deep Work",       "1h"),
        (7200.0, "2h Zen Garden",      "2h"),
    ]

    selected_var = "sakura"
    selected_dur = 1800.0  # Default: 30m ambient second monitor

    def _parse_time_arg(val: str) -> float:
        val = val.strip().lower()
        if val.endswith("h"):
            return max(0.0, float(val[:-1]) * 3600.0)
        if val.endswith("m"):
            return max(0.0, float(val[:-1]) * 60.0)
        if val.endswith("s"):
            return max(0.0, float(val[:-1]))
        return max(0.0, float(val))

    # CLI Direct Flag Parsing
    direct_run = False
    if any(a in args for a in ("-s", "--static", "--instant")):
        selected_dur = 0.0
        direct_run = True
    elif any(a in args for a in ("-q", "--quick", "--10s")):
        selected_dur = 10.0
        direct_run = True
    elif any(a in args for a in ("-f", "--fast")):
        selected_dur = 3.0
        direct_run = True
    elif "--10m" in args:
        selected_dur = 600.0
        direct_run = True
    elif "--30m" in args:
        selected_dur = 1800.0
        direct_run = True
    elif "--1h" in args:
        selected_dur = 3600.0
        direct_run = True
    elif "--2h" in args:
        selected_dur = 7200.0
        direct_run = True

    for i, a in enumerate(args):
        if a in ("-t", "--time") and i + 1 < len(args):
            try:
                selected_dur = _parse_time_arg(args[i + 1])
                direct_run = True
            except ValueError:
                pass

    if any(a in args for a in ("--sakura", "--cherry")):
        selected_var = "sakura"
        direct_run = True
    elif any(a in args for a in ("--momiji", "--maple", "-m")):
        selected_var = "momiji"
        direct_run = True
    elif any(a in args for a in ("--matsu", "--pine", "-p")):
        selected_var = "matsu"
        direct_run = True
    elif any(a in args for a in ("--wisteria", "--fuji", "-w")):
        selected_var = "wisteria"
        direct_run = True
    elif any(a in args for a in ("--fuyu", "--frost", "--winter")):
        selected_var = "fuyu"
        direct_run = True

    # Helper for non-blocking key read
    def _read_char_nb(timeout: float = 0.05) -> Optional[str]:
        if not sys.stdin.isatty():
            return None
        import select, termios, tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            r, _, _ = select.select([sys.stdin], [], [], timeout)
            if r:
                return sys.stdin.read(1)
            return None
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)

    # Interactive Menu if no explicit CLI flags given
    if not direct_run and sys.stdin.isatty():
        dur_idx = 3  # Default: 30m Ambient
        var_keys = ["sakura", "momiji", "matsu", "wisteria", "fuyu"]
        v_idx = 0

        sys.stdout.write("\033[?25l\033[2J")  # Hide cursor and clear screen
        sys.stdout.flush()

        try:
            while True:
                dur_val, dur_label, _ = DUR_PRESETS[dur_idx]
                var_key = var_keys[v_idx]
                v_spec = VARIETIES[var_key]

                c_hi = "\033[38;2;137;180;250m"
                c_acc = v_spec["accent"]
                rst = "\033[0m"
                bld = "\033[1m"
                dim = "\033[2m"

                menu_lines = ["\033[H"]
                menu_lines.append(f" {c_hi}{bld}COREX BOTANICAL STUDIO • AMBIENT ZEN GARDEN{rst}\033[K\n")
                menu_lines.append(f" {dim}Ambient living tree companion for your workstation & second monitor.{rst}\033[K\n")
                menu_lines.append(f" {dim}{'─' * 64}{rst}\033[K\n")
                menu_lines.append(f" {bld}GROWTH DURATION PRESET:{rst}\033[K\n")

                col_items = [
                    (0, "Instant (0s)"),
                    (1, "10s Demo"),
                    (2, "10m Focus"),
                    (3, "30m Ambient"),
                    (4, "1h Deep Work"),
                    (5, "2h Zen Garden"),
                ]
                for row in range(3):
                    i1, l1 = col_items[row]
                    i2, l2 = col_items[row + 3]

                    s1 = f"{c_hi}❯{rst}" if i1 == dur_idx else " "
                    t1 = f"{bld}{c_hi}[{i1+1}] {l1}{rst}" if i1 == dur_idx else f"{dim}[{i1+1}] {l1}{rst}"
                    pad1 = " " * max(1, 24 - len(f"[{i1+1}] {l1}"))

                    s2 = f"{c_hi}❯{rst}" if i2 == dur_idx else " "
                    t2 = f"{bld}{c_hi}[{i2+1}] {l2}{rst}" if i2 == dur_idx else f"{dim}[{i2+1}] {l2}{rst}"

                    menu_lines.append(f"  {s1} {t1}{pad1} {s2} {t2}\033[K\n")

                menu_lines.append(f"\033[K\n")
                menu_lines.append(f" {bld}TREE VARIETY & FOLIAGE:{rst}\033[K\n")
                for vi, vk in enumerate(var_keys):
                    vd = VARIETIES[vk]
                    sel = f"{c_acc}❯{rst}" if vi == v_idx else " "
                    k_char = vk[0].upper()
                    if vi == v_idx:
                        line_str = f"{bld}{c_acc}[{k_char}] {vd['icon']} {vd['name']}{rst}"
                    else:
                        line_str = f"{dim}[{k_char}] {vd['icon']} {vd['name']}{rst}"
                    menu_lines.append(f"  {sel} {line_str}\033[K\n")

                menu_lines.append(f" {dim}{'─' * 64}{rst}\033[K\n")
                cur_dur_name = DUR_PRESETS[dur_idx][1]
                menu_lines.append(f"  {bld}Active Configuration:{rst} {v_spec['icon']} {bld}{v_spec['name']}{rst}  •  {c_hi}{cur_dur_name}{rst}\033[K\n")
                menu_lines.append(f"  {dim}Controls:{rst} [1-6] Duration  [S/M/P/W/F] Variety  {bld}{c_hi}[ENTER]{rst} Start  {dim}[Q]{rst} Exit\033[K\n")
                menu_lines.append(f"\033[J")

                sys.stdout.write("".join(menu_lines))
                sys.stdout.flush()

                k = _read_char_nb(0.15)
                if k:
                    if k in ("\r", "\n", " "):
                        selected_dur = dur_val
                        selected_var = var_key
                        break
                    elif k in ("q", "Q", "\x1b"):
                        sys.stdout.write("\033[2J\033[H\033[?25h")
                        sys.stdout.flush()
                        print(f"\n {dim}Zen Garden cancelled.{rst}\n")
                        return
                    elif k in ("1", "2", "3", "4", "5", "6"):
                        dur_idx = int(k) - 1
                    elif k.lower() == "s":
                        v_idx = 0
                    elif k.lower() == "m":
                        v_idx = 1
                    elif k.lower() == "p":
                        v_idx = 2
                    elif k.lower() == "w":
                        v_idx = 3
                    elif k.lower() == "f":
                        v_idx = 4
        finally:
            sys.stdout.write("\033[?25h")
            sys.stdout.flush()

    # Retrieve selected variety config
    v_info = VARIETIES.get(selected_var, VARIETIES["sakura"])
    accent_col = v_info["accent"]

    # Terminal dimensions & viewport management
    term_cols = shutil.get_terminal_size((80, 24)).columns
    term_lines = shutil.get_terminal_size((80, 24)).lines

    # Adaptive header
    c1 = "\033[38;2;137;180;250m"  # Blue
    c2 = "\033[38;2;180;190;254m"  # Lavender
    c3 = "\033[38;2;203;166;247m"  # Mauve
    c_trunk = "\033[38;2;160;105;55m"
    c_bark = "\033[38;2;130;80;40m"
    c_pot = "\033[38;2;100;110;130m"
    c_moss = "\033[38;2;110;170;90m"
    c_ground = "\033[38;2;147;153;178m"
    rst = "\033[0m"
    dim = "\033[2m"
    bld = "\033[1m"

    width = max(68, min(96, term_cols - 4))
    if term_lines >= 26:
        header_lines = [
            f"   {c1}   ______                     _  __{rst}\033[K\n",
            f"   {c1}  / ____/____   _____ ___     | |/ /{rst}\033[K\n",
            f"   {c2} / /    / __ \\ / ___// _ \\    |   / {rst}\033[K\n",
            f"   {c2}/ /___ / /_/ // /   /  __/   /   |  {rst}\033[K\n",
            f"   {c3}\\____/ \\____//_/    \\___/   /_/|_|  {accent_col}v{VERSION} • {v_info['title']}{rst}\033[K\n",
            f"   {dim}{'─' * max(width, 70)}{rst}\033[K\n",
        ]
        h_count = 6
    else:
        header_lines = [
            f"   {c1}{bld}COREX BOTANICAL STUDIO{rst} • {accent_col}{v_info['title']}{rst}\033[K\n",
            f"   {dim}{'─' * max(width, 68)}{rst}\033[K\n",
        ]
        h_count = 2

    # Canvas height strictly bounded so total lines <= term_lines - 1
    height = max(13, min(22, term_lines - h_count - 3))
    ground_y = height - 1
    pot_y = ground_y - 2
    pot_w = min(30, max(22, width // 3))
    pot_l = (width - pot_w) // 2
    pot_r = pot_l + pot_w

    # Asset generation
    ground_cells = []
    pot_cells = []
    trunk_cells = []
    branch_cells = []
    foliage_cells = []
    petal_cells = []

    # 1. Ground Zen border
    tag = v_info["tag"]
    pad = max(0, width - len(tag) - 2)
    p_l = pad // 2
    p_r = pad - p_l
    g_line = "─" * p_l + tag + "─" * p_r
    for i, ch in enumerate(g_line[:width]):
        ground_cells.append((ground_y, i, ch, c_ground))

    # 2. Pot
    rim = "╭" + "─" * (pot_w - 2) + "╮"
    for i, ch in enumerate(rim):
        pot_cells.append((pot_y - 1, pot_l + i, ch, c_pot))

    soil = "│" + "░" * (pot_w - 2) + "│"
    for i, ch in enumerate(soil):
        pot_cells.append((pot_y, pot_l + i, ch, c_moss if ch == "░" else c_pot))

    base = "╰───┴" + "─" * (pot_w - 10) + "┴───╯"
    for i, ch in enumerate(base):
        pot_cells.append((pot_y + 1, pot_l + i, ch, c_pot))

    # 3. Roots
    tx = width // 2
    ty = pot_y - 1
    root_pattern = [(-3, "/", c_bark), (-2, "(", c_trunk), (-1, "█", c_bark),
                    (0, "█", c_trunk), (1, ")", c_bark), (2, "\\", c_trunk)]
    for rx, rch, rcol in root_pattern:
        if 0 <= tx + rx < width:
            trunk_cells.append((ty, tx + rx, rch, rcol))

    # 4. Trunk
    lean = random.choice([-1, 1])
    cx, cy = float(tx), float(ty - 1)
    trunk_h = max(5, min(8, height // 3))
    for s in range(trunk_h):
        iy = int(round(cy))
        ix = int(round(cx))
        if 0 <= iy < height and 0 <= ix < width - 1:
            trunk_cells.append((iy, ix, "(" if s % 2 == 0 else "|", c_trunk))
            trunk_cells.append((iy, ix + 1, ")" if s % 2 == 0 else "|", c_bark))
        cy -= 1
        if s > 1:
            cx += lean * 0.65

    split_x, split_y = cx, cy

    # 5. Niwaki Cloud Pads
    pads = [
        (split_x - 18, split_y - 1, 8, 2),
        (split_x + 16, split_y - 2, 7, 2),
        (split_x - 2, split_y - 6, 7, 2),
        (split_x + 7, split_y - 4, 6, 2),
        (split_x - 10, split_y - 4, 6, 2),
    ]

    for px, py, rx, ry in pads:
        steps = int(max(abs(px - split_x), abs(py - split_y)))
        bx, by = float(split_x), float(split_y)
        dx = (px - split_x) / max(1, steps)
        dy = (py - split_y) / max(1, steps)
        for _ in range(steps - 2):
            bx += dx
            by += dy
            iy, ix = int(round(by)), int(round(bx))
            if 0 <= iy < pot_y - 1 and 0 <= ix < width:
                ch = "/" if dx < -0.3 else ("\\" if dx > 0.3 else "|")
                if abs(dy) < 0.2:
                    ch = "~"
                branch_cells.append((iy, ix, ch, c_bark))

    seen_foliage = set()
    for px, py, rx, ry in pads:
        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                if (dx / float(rx))**2 + (dy / float(ry))**2 <= 1.0:
                    if random.random() < 0.62:
                        gy, gx = int(round(py + dy)), int(round(px + dx))
                        if 0 <= gy < pot_y - 1 and 0 <= gx < width and (gy, gx) not in seen_foliage:
                            seen_foliage.add((gy, gx))
                            c = random.choice(v_info["leaf_colors"])
                            glyph = random.choice(v_info["leaf_glyphs"])
                            foliage_cells.append((gy, gx, glyph, c))
    random.shuffle(foliage_cells)

    for _ in range(12):
        fx = random.randint(int(split_x - 20), int(split_x + 20))
        fy = random.randint(int(split_y + 1), pot_y)
        if 0 <= fy < pot_y and 0 <= fx < width:
            c = random.choice(v_info["leaf_colors"])
            glyph = random.choice(v_info["falling_glyphs"])
            petal_cells.append((fy, fx, glyph, c))

    total_foliage = len(foliage_cells)

    # Static Mode (Direct print without clearing or cursor loop)
    if selected_dur <= 0.0 or not sys.stdout.isatty():
        for line in header_lines:
            sys.stdout.write(line)
        grid = [[" " for _ in range(width)] for _ in range(height)]
        cols = [["" for _ in range(width)] for _ in range(height)]
        for group in (ground_cells, pot_cells, trunk_cells, branch_cells, foliage_cells, petal_cells):
            for iy, ix, ch, col in group:
                if 0 <= iy < height and 0 <= ix < width:
                    grid[iy][ix] = ch
                    cols[iy][ix] = col
        for r in range(height):
            row = "".join(cols[r][c] + grid[r][c] for c in range(width))
            print("  " + row + rst)
        bar = f"{accent_col}{'█' * 26}{rst}"
        print(f"\n   {v_info['icon']} {bld}{v_info['name']}:{rst} [{bar}] 100% • {accent_col}✔ Bloom Complete!{rst} ({total_foliage} nodes in full splendor)\n")
        return

    # Live Ambient Growth Mode
    sys.stdout.write("\033[2J\033[H\033[?25l")  # Clear screen and hide cursor
    sys.stdout.flush()

    if selected_dur <= 10.0:
        refresh_delay = 0.1
    elif selected_dur <= 60.0:
        refresh_delay = 0.25
    else:
        refresh_delay = 0.5

    t_start = time.time()
    paused = False
    pause_start = 0.0
    total_paused_time = 0.0
    ambient_mode = False
    last_breeze_time = 0.0
    active_petals = list(petal_cells)

    try:
        while True:
            key = _read_char_nb(0.08)
            if key:
                if key in ("q", "Q"):
                    if not ambient_mode:
                        ambient_mode = True
                    else:
                        break
                elif key in ("\x1b",):
                    break
                elif key in (" ", "p", "P"):
                    if not ambient_mode:
                        paused = not paused
                        if paused:
                            pause_start = time.time()
                        else:
                            total_paused_time += (time.time() - pause_start)

            if paused:
                time.sleep(0.15)
                continue

            now = time.time()
            elapsed = (now - t_start) - total_paused_time
            if not ambient_mode and elapsed >= selected_dur:
                ambient_mode = True

            progress = 1.0 if ambient_mode else min(1.0, elapsed / max(0.001, selected_dur))
            pct = int(progress * 100)

            # Build grid for current frame
            grid = [[" " for _ in range(width)] for _ in range(height)]
            cols = [["" for _ in range(width)] for _ in range(height)]

            # 1. Ground & Pot (0% - 15%)
            g_slice = int(len(ground_cells) * min(1.0, progress / 0.10))
            for y, x, ch, col in ground_cells[:g_slice]:
                grid[y][x], cols[y][x] = ch, col
            p_slice = int(len(pot_cells) * min(1.0, progress / 0.15))
            for y, x, ch, col in pot_cells[:p_slice]:
                grid[y][x], cols[y][x] = ch, col

            # 2. Trunk & Roots (12% - 40%)
            t_prog = max(0.0, min(1.0, (progress - 0.12) / 0.28))
            t_slice = int(len(trunk_cells) * t_prog)
            for y, x, ch, col in trunk_cells[:t_slice]:
                grid[y][x], cols[y][x] = ch, col

            # 3. Branches (30% - 65%)
            b_prog = max(0.0, min(1.0, (progress - 0.30) / 0.35))
            b_slice = int(len(branch_cells) * b_prog)
            for y, x, ch, col in branch_cells[:b_slice]:
                grid[y][x], cols[y][x] = ch, col

            # 4. Foliage Bloom (55% - 92%)
            f_prog = max(0.0, min(1.0, (progress - 0.55) / 0.37))
            f_slice = int(len(foliage_cells) * f_prog)
            for i, (y, x, glyph, col) in enumerate(foliage_cells[:f_slice]):
                if f_prog < 0.85 and i > f_slice * 0.7:
                    grid[y][x], cols[y][x] = "·", col
                else:
                    grid[y][x], cols[y][x] = glyph, col

            # 5. Petals
            if ambient_mode:
                if now - last_breeze_time > 3.0:
                    last_breeze_time = now
                    active_petals = []
                    for _ in range(random.randint(6, 12)):
                        fx = random.randint(max(1, int(split_x - 20)), min(width - 2, int(split_x + 20)))
                        fy = random.randint(max(1, int(split_y + 1)), pot_y)
                        if grid[fy][fx] == " ":
                            active_petals.append((fy, fx, random.choice(v_info["falling_glyphs"]), random.choice(v_info["leaf_colors"])))
                for y, x, ch, col in active_petals:
                    if 0 <= y < height and 0 <= x < width and grid[y][x] == " ":
                        grid[y][x], cols[y][x] = ch, col
            else:
                pt_prog = max(0.0, min(1.0, (progress - 0.80) / 0.20))
                pt_slice = int(len(petal_cells) * pt_prog)
                for y, x, ch, col in petal_cells[:pt_slice]:
                    if 0 <= y < height and 0 <= x < width and grid[y][x] == " ":
                        grid[y][x], cols[y][x] = ch, col

            # Frame buffer rendering via Cursor Home \033[H
            frame_buffer = ["\033[H"]
            frame_buffer.extend(header_lines)
            for r in range(height):
                row_str = "".join(cols[r][c] + grid[r][c] for c in range(width))
                frame_buffer.append("  " + row_str + f"{rst}\033[K\n")

            bar_len = 24
            filled = int(progress * bar_len)
            bar_str = f"{accent_col}{'█' * filled}{dim}{'░' * (bar_len - filled)}{rst}"

            rem_sec = max(0.0, selected_dur - elapsed)
            if selected_dur >= 3600.0:
                rh = int(rem_sec) // 3600
                rm = (int(rem_sec) % 3600) // 60
                rs = int(rem_sec) % 60
                t_str = f"{rh:02d}:{rm:02d}:{rs:02d}"
            elif selected_dur >= 60.0:
                rm = int(rem_sec) // 60
                rs = int(rem_sec) % 60
                t_str = f"{rm:02d}:{rs:02d}"
            else:
                t_str = f"{rem_sec:4.1f}s"

            if not ambient_mode:
                status_str = f"   {v_info['icon']} {bld}Living Ambient:{rst} [{bar_str}] {pct:>3}% • {accent_col}{t_str} remaining{rst} • {f_slice} buds • {dim}[Q] Finish  [Space] Pause{rst}\033[K"
            else:
                status_str = f"   {v_info['icon']} {bld}{v_info['title']}:{rst} [{accent_col}{'█' * bar_len}{rst}] 100% • {accent_col}✔ Full Bloom • Ambient Mode{rst} • {dim}[Q/Esc] Exit{rst}\033[K"

            frame_buffer.append(status_str + "\n\033[J")
            sys.stdout.write("".join(frame_buffer))
            sys.stdout.flush()

            time.sleep(refresh_delay)

    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\033[?25h\n")
        sys.stdout.flush()
        print(f"   {dim}🌿 Zen Garden resting peacefully.{rst}\n")

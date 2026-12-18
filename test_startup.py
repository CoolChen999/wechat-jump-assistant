"""Startup, transition, cancellation and selected-window recognition regressions."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import runner
import window
from locator import View, marker
from test_locator import sample_frame
from vision import cv2, np, score, start_button


def menu_frame():
    f = np.full((1242, 661, 3), 160, np.uint8)
    cv2.rectangle(f, (170, 300), (490, 330), (255, 255, 255), -1)
    cv2.rectangle(f, (175, 825), (487, 919), (255, 255, 255), -1)
    cv2.rectangle(f, (230, 855), (255, 880), (80, 200, 30), -1)
    cv2.rectangle(f, (310, 855), (390, 883), (20, 20, 20), -1)
    assert start_button(f) == (331, 872)
    return f


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Stop:
    def __init__(self, clock, cancel_at=None):
        self.clock = clock
        self.cancel_at = cancel_at
        self.flag = False

    def is_set(self):
        return self.flag

    def wait(self, seconds):
        self.clock.sleep(seconds)
        if self.cancel_at is not None and self.clock.now >= self.cancel_at:
            self.flag = True
        return self.flag


class LoadingGame:
    def __init__(self, clock, load_seconds):
        self.clock = clock
        self.load_seconds = load_seconds
        self.clicked_at = None
        self.holds = []
        self.points = 0
        self.last_frame_error = '正在等待游戏计分画面'

    def frame(self):
        if self.clicked_at is None:
            return menu_frame()
        if self.clock.now - self.clicked_at < self.load_seconds:
            return np.zeros((1242, 661, 3), np.uint8)
        return sample_frame(self.points)

    def hold(self, ms, **kwargs):
        self.holds.append(ms)
        if kwargs:
            self.clicked_at = self.clock.now
        else:
            self.points += 1
        return ms


class StartupRegression(unittest.TestCase):
    def run_game(self, load_seconds, cancel_at=None, **kwargs):
        clock = Clock()
        stop = Stop(clock, cancel_at)
        game = LoadingGame(clock, load_seconds)
        with tempfile.TemporaryDirectory() as folder:
            with (patch.object(runner, 'log_root', return_value=Path(folder)),
                  patch.object(runner, 'getkey', return_value=0),
                  patch.object(runner.time, 'monotonic', clock.monotonic),
                  patch.object(runner.time, 'sleep', clock.sleep)):
                result = runner.run(game=game, stop=stop, goal=1,
                                    continue_after_goal=False, report=lambda _: None,
                                    **kwargs)
            files = {p.name: p.read_bytes() for p in Path(folder).rglob('*') if p.is_file()}
        return result, game, clock, files

    def test_slow_start_reaches_first_jump(self):
        result, game, clock, _ = self.run_game(8.0)
        self.assertIn('已达标', result)
        self.assertEqual(len(game.holds), 2)  # One menu click, one actual jump.
        self.assertGreater(clock.now, 8)

    def test_startup_can_be_cancelled(self):
        result, game, clock, _ = self.run_game(12, cancel_at=3)
        self.assertEqual(result, '已停止')
        self.assertEqual(game.holds, [55])
        self.assertLess(clock.now, 3.3)

    def test_timeout_is_visible_and_saved(self):
        messages = []
        result, game, clock, files = self.run_game(100, status=messages.append)
        self.assertIn('等待游戏进入超时', result)
        self.assertEqual(game.holds, [55])
        self.assertTrue(any('等待游戏' in m for m in messages))
        self.assertIn('diagnostic.json', files)
        self.assertIn('等待游戏进入超时', files['diagnostic.json'].decode('utf-8'))
        self.assertLess(clock.now, 21)

    def test_success_reports_waiting_before_progress(self):
        messages = []
        result, _, _, _ = self.run_game(6, status=messages.append)
        self.assertIn('已达标', result)
        self.assertTrue(any('等待游戏' in m for m in messages))


class SelectedWindowRegression(unittest.TestCase):
    def game(self, f):
        target = window.Target(123, 456, (661, 1242), View(0, 66, 661, 1176),
                               '菜单', 'Test game', 'wechatappex.exe')
        with patch.object(window.Game, 'check', return_value=(661, 1242)):
            game = window.Game(target)
        return game

    def test_first_frame_without_bottom_marker(self):
        f = sample_frame(0)
        f[1120:] = (235, 225, 208)
        self.assertFalse(marker(f))
        game = self.game(f)
        with (patch.object(window.Game, 'check', return_value=(661, 1242)),
              patch.object(window, 'capture', return_value=f)):
            actual = game.frame()
        self.assertEqual(score(actual), 0)
        self.assertEqual(game.authorized, (0, None))

    def test_unrelated_pixels_never_authorize_a_press(self):
        f = np.full((1242, 661, 3), 245, np.uint8)
        game = self.game(f)
        with (patch.object(window.Game, 'check', return_value=(661, 1242)),
              patch.object(window, 'capture', return_value=f)):
            game.frame()
        self.assertIsNone(game.authorized)

    def test_menu_crop_is_relocated_for_first_board(self):
        f = sample_frame(0)
        game = self.game(f)
        game.view = View(0, 0, 661, 1176)
        game.relocate_pending = True
        with (patch.object(window.Game, 'check', return_value=(661, 1242)),
              patch.object(window, 'capture', return_value=f)):
            self.assertEqual(score(game.frame()), 0)
        self.assertEqual(game.view, View(0, 66, 661, 1176))
        self.assertFalse(game.relocate_pending)

    def test_markerless_board_can_receive_jump(self):
        f = sample_frame(0)
        f[1120:] = (235, 225, 208)
        game = self.game(f)
        with (patch.object(window.Game, 'check', return_value=(661, 1242)),
              patch.object(window, 'capture', return_value=f),
              patch.object(window, 'receiver', return_value=123),
              patch.object(window, 'origin', return_value=1),
              patch.object(window, 'convert', return_value=1),
              patch.object(window, 'size', return_value=(661, 1242)),
              patch.object(window, 'post', return_value=1) as post):
            game.frame()
            game.hold(10)
        self.assertEqual([c.args[1] for c in post.call_args_list], [0x201, 0x202])
        self.assertIsNone(game.authorized)

    def test_changed_board_cannot_receive_stale_jump(self):
        f = sample_frame(0)
        f[1120:] = (235, 225, 208)
        game = self.game(f)
        with (patch.object(window.Game, 'check', return_value=(661, 1242)),
              patch.object(window, 'capture', side_effect=[f, sample_frame(1)]),
              patch.object(window, 'post') as post):
            game.frame()
            with self.assertRaisesRegex(RuntimeError, '计分画面变化'):
                game.hold(10)
        post.assert_not_called()


if __name__ == '__main__':
    unittest.main()

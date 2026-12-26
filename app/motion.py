"""Motion system — one small engine behind every transition in the app.

Everything that moves is a :class:`Value`: a number that glides to a target
and repaints its owner on the way. Values only run while something is changing,
so an idle window draws no frames, and one switch (``set_enabled``) turns all
motion into instant state changes for "Reduce motion".
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QObject, QPoint, QVariantAnimation

# Durations in milliseconds: feedback, state changes, and larger surfaces.
FAST = 120
BASE = 190
SLOW = 280

OUT = QEasingCurve(QEasingCurve.Type.OutCubic)
IN = QEasingCurve(QEasingCurve.Type.InCubic)
IN_OUT = QEasingCurve(QEasingCurve.Type.InOutCubic)
SPRING = QEasingCurve(QEasingCurve.Type.OutBack)
SPRING.setOvershoot(2.2)

_enabled = True


def enabled() -> bool:
    return _enabled


def set_enabled(value: bool) -> None:
    global _enabled
    _enabled = bool(value)


def stop_all(app, windows=()) -> None:
    """Stop every animation before the process ends.

    Qt's shared animation timer is torn down while Windows unloads the
    process, and can deadlock there if it is still ticking. That would leave
    an invisible Vox running after its window closed.
    """
    set_enabled(False)
    for root in (app, *windows):
        for animation in root.findChildren(QAbstractAnimation):
            animation.stop()
    # The timer itself is only released from the event loop.
    app.processEvents()


class Value(QObject):
    """An animated float that belongs to a widget."""

    def __init__(
        self,
        owner,
        value: float = 0.0,
        on_change: Callable[[], None] | None = None,
        steps: int = 0,
    ) -> None:
        """``steps`` caps repaints for motion that repeats during a session."""
        super().__init__(owner)
        self._owner = owner
        self._steps = steps
        self._value = self._from = self._target = float(value)
        self._on_change = on_change or owner.update
        self._delay = 0
        self._curve = OUT
        self._done: Callable[[], None] | None = None
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(self._step)
        self._anim.finished.connect(self._finish)

    def __call__(self) -> float:
        return self._value

    @property
    def target(self) -> float:
        return self._target

    def running(self) -> bool:
        return self._anim.state() == QVariantAnimation.State.Running

    def set(self, value: float) -> None:
        """Jump to ``value`` and drop any transition in progress."""
        self._anim.stop()
        self._done = None
        self._value = self._target = float(value)
        self._on_change()

    def to(
        self,
        target: float,
        ms: int = BASE,
        curve: QEasingCurve = OUT,
        delay: int = 0,
        done: Callable[[], None] | None = None,
    ) -> None:
        """Glide to ``target``; jumps when motion is off or nobody can see it."""
        target = float(target)
        if target == self._target and self.running():
            self._done = done
            return
        self._anim.stop()
        self._done = None
        if (
            not _enabled
            or target == self._value
            or not self._owner.isVisible()
            or self._owner.window().isMinimized()
        ):
            self.set(target)
            if done is not None:
                done()
            return
        self._from, self._target = self._value, target
        self._curve, self._delay, self._done = curve, delay, done
        self._anim.setDuration(delay + ms)
        self._anim.start()

    def _step(self, raw) -> None:
        total = self._anim.duration()
        elapsed = float(raw) * total - self._delay
        progress = max(0.0, min(1.0, elapsed / max(1, total - self._delay)))
        eased = self._curve.valueForProgress(progress)
        value = self._from + (self._target - self._from) * eased
        if self._steps and abs(value - self._value) < 1.0 / self._steps:
            return
        self._value = value
        self._on_change()

    def _finish(self) -> None:
        self._value = self._target
        self._on_change()
        done, self._done = self._done, None
        if done is not None:
            done()


class WindowMotion:
    """Fade-and-rise entrance and exit for a top-level window."""

    def __init__(self, window, rise: int = 14) -> None:
        self._window = window
        self._rise = rise
        self._home: QPoint | None = None
        self._parked: QPoint | None = None
        self._shown = Value(window, 1.0, self._apply)

    def enter(self, ms: int = SLOW) -> None:
        if not _enabled:
            self._window.setWindowOpacity(1.0)
            return
        self._remember()
        if self._parked is not None:
            # A hidden window may report where its exit ended; start from home.
            self._home, self._parked = self._parked, None
        self._shown.set(0.0)
        self._shown.to(1.0, ms)

    def leave(self, done: Callable[[], None], ms: int = 150) -> None:
        self._remember()
        self._shown.to(0.0, ms, IN, done=done)

    def settle(self) -> None:
        """Finish at once, e.g. because the user started dragging."""
        if self._shown.running():
            self._shown.set(1.0)

    def reset(self) -> None:
        """Make a hidden window ready to be shown again."""
        self._shown.set(1.0)
        self._parked, self._home = self._home, None

    def _remember(self) -> None:
        if self._shown.running():
            return
        fixed = self._window.isMaximized() or self._window.isFullScreen()
        self._home = None if fixed else self._window.pos()

    def _apply(self) -> None:
        shown = max(0.0, min(1.0, self._shown()))
        self._window.setWindowOpacity(shown)
        if self._home is not None:
            self._window.move(self._home + QPoint(0, round(self._rise * (1.0 - shown))))

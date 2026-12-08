"""Record Coralis' own window as the user sees it, with the sound it plays (Mac: ScreenCaptureKit).

Only Coralis is recorded: the picture comes from Coralis' windows alone (other programs are never in
it, even if they cover it) and the sound from Coralis alone. macOS asks once for the «Grabación de
pantalla» permission, as for any program that records the screen. Needs macOS 15 or newer (the
recording straight to an .mp4 file arrived there)."""

from __future__ import annotations

import os
import sys
import threading

AVAILABLE = sys.platform == "darwin"


class RecorderError(Exception):
    pass


def _wait(start, what: str, timeout: float = 15.0):
    """Call an Apple API that answers through a completion handler, and wait for the answer."""
    box, done = {}, threading.Event()

    def handler(*args):
        box["args"] = args
        done.set()

    start(handler)
    if not done.wait(timeout):
        raise RecorderError(f"El sistema no respondió ({what}).")
    return box["args"]


def has_permission() -> bool:
    import Quartz
    return bool(Quartz.CGPreflightScreenCaptureAccess())


def ask_permission() -> bool:
    """Shows macOS' own question (only the first time; afterwards it is in Ajustes del Sistema)."""
    import Quartz
    return bool(Quartz.CGRequestScreenCaptureAccess())


def supported() -> bool:
    if not AVAILABLE:
        return False
    try:
        import ScreenCaptureKit
        return hasattr(ScreenCaptureKit, "SCRecordingOutput")
    except Exception:  # noqa: BLE001
        return False


_Delegate = None


def _delegate_class():
    global _Delegate
    if _Delegate is None:
        import objc
        from Foundation import NSObject

        class CoralisRecordingDelegate(NSObject):
            def init(self):
                self = objc.super(CoralisRecordingDelegate, self).init()
                self.finished = threading.Event()
                self.error = None
                return self

            def recordingOutputDidStartRecording_(self, out):
                pass

            def recordingOutputDidFinishRecording_(self, out):
                self.finished.set()

            def recordingOutput_didFailWithError_(self, out, error):
                self.error = str(error.localizedDescription()) if error else "error"
                self.finished.set()

            def stream_didStopWithError_(self, stream, error):
                self.error = str(error.localizedDescription()) if error else "error"
                self.finished.set()

        _Delegate = CoralisRecordingDelegate
    return _Delegate


class WindowRecorder:
    """start(path) … stop(): an .mp4 of Coralis (picture of its window + its sound)."""

    def __init__(self):
        self.stream = None
        self.delegate = None
        self.path = None

    @property
    def recording(self) -> bool:
        return self.stream is not None

    def start(self, path: str) -> None:
        import ScreenCaptureKit as SCK
        from AVFoundation import AVFileTypeMPEG4, AVVideoCodecTypeH264
        from CoreMedia import CMTimeMake
        from Foundation import NSURL

        if self.stream is not None:
            raise RecorderError("Ya se está grabando.")
        content, error = _wait(
            lambda h: SCK.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(
                True, True, h), "buscar la ventana")
        if content is None:
            raise RecorderError("macOS no dejó grabar la pantalla. Da permiso a Coralis en Ajustes del Sistema → "
                                "Privacidad y seguridad → Grabación de pantalla (y abre Coralis otra vez).")
        pid = os.getpid()
        mine = [w for w in content.windows() if w.owningApplication() is not None
                and w.owningApplication().processID() == pid and w.frame().size.width > 200]
        if not mine:
            raise RecorderError("No encontré la ventana de Coralis.")
        win = max(mine, key=lambda w: w.frame().size.width * w.frame().size.height)
        app = win.owningApplication()
        # the display where the window is, with ONLY Coralis drawn in it (nothing of other programs), cut to
        # the window: unlike a single-window capture, this one also brings the sound WebKit plays for it
        frame = win.frame()
        display = next((d for d in content.displays()
                        if d.frame().origin.x <= frame.origin.x + frame.size.width / 2 < d.frame().origin.x + d.frame().size.width
                        and d.frame().origin.y <= frame.origin.y + frame.size.height / 2 < d.frame().origin.y + d.frame().size.height),
                       content.displays()[0])
        # every other program left out: their windows are not drawn and their sound is not heard. WebKit plays
        # Coralis' sound from a helper process that is not one of them, so it is heard (including only Coralis
        # would leave the recording silent)
        others = [a for a in content.applications() if a.processID() != app.processID()]
        flt = SCK.SCContentFilter.alloc().initWithDisplay_excludingApplications_exceptingWindows_(display, others, [])
        scale = float(flt.pointPixelScale()) if hasattr(flt, "pointPixelScale") else 2.0
        cfg = SCK.SCStreamConfiguration.alloc().init()
        dx, dy = frame.origin.x - display.frame().origin.x, frame.origin.y - display.frame().origin.y
        cfg.setSourceRect_(((dx, dy), (frame.size.width, frame.size.height)))
        w, h = int(frame.size.width * scale) // 2 * 2, int(frame.size.height * scale) // 2 * 2
        cfg.setWidth_(w)
        cfg.setHeight_(h)
        cfg.setMinimumFrameInterval_(CMTimeMake(1, 30))
        cfg.setShowsCursor_(True)
        cfg.setCapturesAudio_(True)
        cfg.setExcludesCurrentProcessAudio_(False)
        cfg.setSampleRate_(48000)
        cfg.setChannelCount_(2)

        self.delegate = _delegate_class().alloc().init()
        stream = SCK.SCStream.alloc().initWithFilter_configuration_delegate_(flt, cfg, self.delegate)
        rc = SCK.SCRecordingOutputConfiguration.alloc().init()
        rc.setOutputURL_(NSURL.fileURLWithPath_(path))
        rc.setOutputFileType_(AVFileTypeMPEG4)
        rc.setVideoCodecType_(AVVideoCodecTypeH264)   # plays everywhere (WhatsApp included)
        out = SCK.SCRecordingOutput.alloc().initWithConfiguration_delegate_(rc, self.delegate)
        ok, err = stream.addRecordingOutput_error_(out, None)
        if not ok:
            raise RecorderError(f"No se pudo preparar la grabación: {err}")
        (error,) = _wait(lambda h: stream.startCaptureWithCompletionHandler_(h), "empezar a grabar")
        if error is not None:
            raise RecorderError(f"No se pudo empezar a grabar: {error.localizedDescription()}")
        self.stream, self.path, self._out = stream, path, out

    def stop(self) -> str:
        """Ends the recording and returns the file's path (written completely)."""
        if self.stream is None:
            raise RecorderError("No se estaba grabando.")
        stream, self.stream = self.stream, None
        _wait(lambda h: stream.stopCaptureWithCompletionHandler_(h), "terminar la grabación")
        self.delegate.finished.wait(15)
        if self.delegate.error:
            raise RecorderError(f"La grabación falló: {self.delegate.error}")
        return self.path

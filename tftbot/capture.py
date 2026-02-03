import time
import dxcam


class ScreenCapture:
    """
    Captures frames from the screen using dxcam.

    region: tuple[int,int,int,int] = (left, top, right, bottom) in screen coords
    If region is None, captures the full screen.
    """

    def __init__(self, region=None):
        self.region = region
        self.cam = dxcam.create(output_color="BGR")
        # Give dxcam a brief moment to initialize so the first grab is reliable.
        time.sleep(0.15)

    def grab(self):
        # Returns a BGR frame or None if the game is minimized or not visible.
        return self.cam.grab(region=self.region)

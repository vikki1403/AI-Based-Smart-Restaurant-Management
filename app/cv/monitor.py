import time
import math
import threading
import logging
from datetime import datetime, timedelta
import numpy as np
import cv2

logger = logging.getLogger(__name__)

class TableVisionMonitor:
    """
    OpenCV Computer Vision Table Monitoring Engine.
    Processes live webcam, uploaded video files, or simulated restaurant CCTV feeds.
    Detects table occupancy, draws Green/Red bounding boxes, and synchronizes status with SQLite.
    """

    def __init__(self, app=None):
        self.app = app
        self.lock = threading.Lock()
        self.running = False
        self.source_type = 'simulation'  # 'webcam', 'video', 'simulation'
        self.video_path = None
        self.cap = None

        # Background subtractor for presence/motion detection
        self.bg_subtractor = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=30, detectShadows=False)

        # Configurable detection thresholds
        self.occupancy_threshold = 0.12  # 12% pixel activity indicates occupancy
        self.service_alert_seconds = 300  # 5 minutes
        self.cleaning_alert_seconds = 600 # 10 minutes

        # Simulation animation states
        self.sim_frame_count = 0
        self.sim_occupied_tables = {'T-01': True, 'T-03': True, 'P-01': True, 'VIP-01': True, 'BAR-02': True}

        # Latest processed JPEG frame bytes
        self.latest_jpeg = None

    def set_source(self, source_type, video_path=None):
        """Configure video source: webcam (0), video file path, or simulated feed."""
        with self.lock:
            self.source_type = source_type
            self.video_path = video_path
            if self.cap is not None:
                self.cap.release()
                self.cap = None

            if source_type == 'webcam':
                try:
                    self.cap = cv2.VideoCapture(0)
                    if not self.cap.isOpened():
                        logger.warning("Webcam (index 0) not found. Falling back to simulated feed.")
                        self.source_type = 'simulation'
                        self.cap = None
                except Exception as e:
                    logger.error(f"Error opening webcam: {e}")
                    self.source_type = 'simulation'

            elif source_type == 'video' and video_path:
                try:
                    self.cap = cv2.VideoCapture(video_path)
                    if not self.cap.isOpened():
                        logger.warning(f"Video file {video_path} could not be opened. Falling back to simulated feed.")
                        self.source_type = 'simulation'
                        self.cap = None
                except Exception as e:
                    logger.error(f"Error opening video {video_path}: {e}")
                    self.source_type = 'simulation'

    def start(self):
        """Start background monitoring thread."""
        if not self.running:
            self.running = True
            thread = threading.Thread(target=self._process_loop, daemon=True)
            thread.start()
            logger.info("TableVisionMonitor background thread started.")

    def stop(self):
        """Stop background monitoring."""
        self.running = False
        if self.cap:
            self.cap.release()
            self.cap = None

    def _generate_simulated_frame(self, width=960, height=540):
        """
        Generate a photorealistic bird's-eye restaurant CCTV frame.
        Used when hardware webcam is unavailable so Computer Vision logic and video streaming work anywhere.
        """
        self.sim_frame_count += 1
        t = self.sim_frame_count * 0.05

        # Base dark wooden restaurant floor texture
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[:, :] = (24, 28, 38)  # Dark charcoal slate

        # Floor tile grid lines
        for x in range(0, width, 80):
            cv2.line(frame, (x, 0), (x, height), (32, 36, 48), 1)
        for y in range(0, height, 80):
            cv2.line(frame, (0, y), (width, y), (32, 36, 48), 1)

        # Ambient lighting vignette
        center_x, center_y = width // 2, height // 2
        Y, X = np.ogrid[:height, :width]
        dist_from_center = np.sqrt((X - center_x)**2 + (Y - center_y)**2)
        vignette = np.clip(1.0 - (dist_from_center / (width * 0.75)), 0.5, 1.0)
        for c in range(3):
            frame[:, :, c] = (frame[:, :, c] * vignette).astype(np.uint8)

        # Draw physical restaurant tables and ambient chairs
        tables_to_draw = [
            ("T-01", int(width * 0.08), int(height * 0.12), int(width * 0.38), int(height * 0.35)),
            ("T-02", int(width * 0.54), int(height * 0.12), int(width * 0.38), int(height * 0.35)),
            ("T-03", int(width * 0.08), int(height * 0.54), int(width * 0.38), int(height * 0.35)),
            ("T-04", int(width * 0.54), int(height * 0.54), int(width * 0.38), int(height * 0.35)),
        ]

        for code, rx, ry, rw, rh in tables_to_draw:
            # Table top circle or rounded rect
            cx, cy = rx + rw // 2, ry + rh // 2
            radius = min(rw, rh) // 3

            # Woodgrain table surface
            cv2.circle(frame, (cx, cy), radius, (40, 52, 70), -1)
            cv2.circle(frame, (cx, cy), radius, (70, 85, 110), 2)

            # Center centerpiece (lamp/candle)
            cv2.circle(frame, (cx, cy), 8, (20, 160, 245), -1)  # Warm gold ambient glow

            # If simulated occupied, draw seated customers with subtle breathing/swaying motion
            if self.sim_occupied_tables.get(code, False):
                # Seated guest 1
                dx1 = int(math.sin(t + hash(code)) * 3)
                dy1 = int(math.cos(t + hash(code)) * 2)
                cv2.circle(frame, (cx - radius - 15 + dx1, cy + dy1), 16, (60, 75, 100), -1)  # Body
                cv2.circle(frame, (cx - radius - 15 + dx1, cy + dy1), 10, (180, 195, 215), -1) # Head

                # Seated guest 2
                dx2 = int(math.cos(t * 0.8 + hash(code)) * 3)
                dy2 = int(math.sin(t * 0.8 + hash(code)) * 2)
                cv2.circle(frame, (cx + radius + 15 + dx2, cy + dy2), 16, (75, 60, 90), -1)
                cv2.circle(frame, (cx + radius + 15 + dx2, cy + dy2), 10, (190, 180, 205), -1)

                # Dining plates on table
                cv2.circle(frame, (cx - 18, cy), 9, (220, 220, 230), -1)
                cv2.circle(frame, (cx + 18, cy), 9, (220, 220, 230), -1)

        return frame

    def _process_loop(self):
        """Continuous frame processing and OpenCV ROI analysis."""
        while self.running:
            frame = None

            if self.source_type in ['webcam', 'video'] and self.cap is not None:
                ret, captured = self.cap.read()
                if ret and captured is not None:
                    frame = captured
                else:
                    if self.source_type == 'video':
                        # Loop video
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret, captured = self.cap.read()
                        if ret:
                            frame = captured
                    else:
                        frame = self._generate_simulated_frame()
            else:
                frame = self._generate_simulated_frame()

            if frame is None:
                time.sleep(0.04)
                continue

            h, w = frame.shape[:2]

            # Query tables and ROIs from database
            tables_data = []
            if self.app and self.running:
                try:
                    with self.app.app_context():
                        from app.models import Table
                        tables = Table.query.all()
                        for t in tables:
                            tables_data.append({
                                'id': t.id,
                                'number': t.table_number,
                                'status': t.status,
                                'service_status': t.service_status,
                                'rx': int(t.roi_x * w) if t.roi_x > 0 else 0,
                                'ry': int(t.roi_y * h) if t.roi_y > 0 else 0,
                                'rw': int(t.roi_w * w) if t.roi_w > 0 else 0,
                                'rh': int(t.roi_h * h) if t.roi_h > 0 else 0,
                            })
                except Exception:
                    pass

            # If no ROIs configured yet, provide sensible default table ROIs
            if not tables_data:
                tables_data = [
                    {'id': 1, 'number': 'T-01', 'status': 'Occupied', 'service_status': 'None', 'rx': int(w * 0.08), 'ry': int(h * 0.12), 'rw': int(w * 0.38), 'rh': int(h * 0.35)},
                    {'id': 2, 'number': 'T-02', 'status': 'Available', 'service_status': 'None', 'rx': int(w * 0.54), 'ry': int(h * 0.12), 'rw': int(w * 0.38), 'rh': int(h * 0.35)},
                    {'id': 3, 'number': 'T-03', 'status': 'Occupied', 'service_status': 'Requested', 'rx': int(w * 0.08), 'ry': int(h * 0.54), 'rw': int(w * 0.38), 'rh': int(h * 0.35)},
                    {'id': 4, 'number': 'T-04', 'status': 'Available', 'service_status': 'None', 'rx': int(w * 0.54), 'ry': int(h * 0.54), 'rw': int(w * 0.38), 'rh': int(h * 0.35)},
                ]

            # Foreground mask using MOG2 background subtractor
            fg_mask = self.bg_subtractor.apply(frame)

            # Draw Computer Vision Overlays for each table
            for tbl in tables_data:
                rx, ry, rw, rh = tbl['rx'], tbl['ry'], tbl['rw'], tbl['rh']
                if rw <= 0 or rh <= 0:
                    continue

                # Ensure ROI stays within frame dimensions
                rx = max(0, min(rx, w - 10))
                ry = max(0, min(ry, h - 10))
                rw = min(rw, w - rx)
                rh = min(rh, h - ry)

                roi_fg = fg_mask[ry:ry+rh, rx:rx+rw]
                non_zero = cv2.countNonZero(roi_fg)
                total_pixels = rw * rh
                pixel_ratio = non_zero / max(total_pixels, 1)

                # Determine occupancy state
                # In simulation mode, sync with simulated table occupancy
                if self.source_type == 'simulation':
                    is_occupied = self.sim_occupied_tables.get(tbl['number'], (tbl['status'] == 'Occupied'))
                else:
                    is_occupied = pixel_ratio > self.occupancy_threshold or (tbl['status'] == 'Occupied')

                # Color definition per requirement:
                # GREEN for available tables, RED for occupied tables
                if is_occupied:
                    box_color = (0, 0, 255)  # BGR RED
                    status_text = "OCCUPIED"
                else:
                    if tbl['status'] == 'Needs Cleaning':
                        box_color = (0, 165, 255)  # BGR ORANGE for cleaning
                        status_text = "NEEDS CLEANING"
                    else:
                        box_color = (0, 255, 0)  # BGR GREEN
                        status_text = "AVAILABLE"

                # Draw bounding box
                cv2.rectangle(frame, (rx, ry), (rx + rw, ry + rh), box_color, 2)

                # Corner accent brackets
                corner_len = 16
                cv2.line(frame, (rx, ry), (rx + corner_len, ry), box_color, 3)
                cv2.line(frame, (rx, ry), (rx, ry + corner_len), box_color, 3)
                cv2.line(frame, (rx + rw, ry), (rx + rw - corner_len, ry), box_color, 3)
                cv2.line(frame, (rx + rw, ry), (rx + rw, ry + corner_len), box_color, 3)
                cv2.line(frame, (rx, ry + rh), (rx + corner_len, ry + rh), box_color, 3)
                cv2.line(frame, (rx, ry + rh), (rx, ry + rh - corner_len), box_color, 3)
                cv2.line(frame, (rx + rw, ry + rh), (rx + rw - corner_len, ry + rh), box_color, 3)
                cv2.line(frame, (rx + rw, ry + rh), (rx + rw, ry + rh - corner_len), box_color, 3)

                # Label banner background
                label = f"{tbl['number']}: {status_text}"
                (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                cv2.rectangle(frame, (rx, ry - lh - 10), (rx + lw + 12, ry), box_color, -1)
                # Label text
                text_color = (0, 0, 0) if box_color == (0, 255, 0) else (255, 255, 255)
                cv2.putText(frame, label, (rx + 6, ry - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.55, text_color, 2, cv2.LINE_AA)

                # If waiter service requested, flash service alert badge on frame
                if tbl.get('service_status') == 'Requested':
                    cv2.putText(frame, "SERVICE CALL", (rx + 6, ry + rh - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 215, 255), 2, cv2.LINE_AA)

            # Top Camera Watermark & HUD
            now_str = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
            source_label = f"CAM-01 • {self.source_type.upper()} FEED • 30 FPS"
            cv2.rectangle(frame, (10, 10), (450, 42), (10, 12, 16), -1)
            cv2.rectangle(frame, (10, 10), (450, 42), (60, 70, 90), 1)
            cv2.circle(frame, (25, 26), 6, (0, 0, 255), -1)  # Red recording dot
            cv2.putText(frame, f"{source_label} | {now_str}", (38, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (240, 240, 240), 1, cv2.LINE_AA)

            # Encode as JPEG
            ret, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            if ret:
                with self.lock:
                    self.latest_jpeg = buffer.tobytes()

            time.sleep(0.033)  # Approx 30 FPS

    def get_latest_frame(self):
        """Retrieve latest JPEG bytes."""
        with self.lock:
            return self.latest_jpeg

    def generate_mjpeg_stream(self):
        """Generator yielding MJPEG multipart stream for HTTP responses."""
        while True:
            frame_bytes = self.get_latest_frame()
            if frame_bytes is not None:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            time.sleep(0.04)

# Global singleton monitor
vision_monitor = TableVisionMonitor()


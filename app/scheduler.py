import time
import sys
import signal
import logging
from typing import Callable
import schedule

logger = logging.getLogger("finops")

class ServiceScheduler:
    """Manages the background execution loop using the schedule package."""
    
    def __init__(self):
        self.running = True
        # Connect signals for graceful termination
        signal.signal(signal.SIGINT, self._graceful_shutdown)
        signal.signal(signal.SIGTERM, self._graceful_shutdown)

    def _graceful_shutdown(self, signum, frame):
        logger.info("Termination signal received. Shutting down scheduler gracefully...")
        self.running = False

    def start(self, job_func: Callable, run_time_at: str = "01:00") -> None:
        """
        Starts the blocking scheduling loop.
        Runs job_func daily at run_time_at (default: 01:00 AM).
        """
        logger.info(f"Scheduling daily data fetch job at {run_time_at}...")
        
        # Schedule the job
        schedule.every().day.at(run_time_at).do(job_func)
        
        # Also run once immediately upon scheduler start as a warm-up
        logger.info("Executing initial warm-up run...")
        job_func()
        
        print(f"\nScheduler running in background. Press Ctrl+C to exit...\n")
        
        while self.running:
            try:
                schedule.run_pending()
                time.sleep(1)
            except Exception as e:
                logger.error(f"Error inside scheduler thread execution loop: {e}")
                time.sleep(5) # Delay and continue
                
        logger.info("Scheduler daemon has stopped.")

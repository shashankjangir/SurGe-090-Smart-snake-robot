"""Stream a run's telemetry to a JSON array and publish it after cleanup."""
import json
from pathlib import Path
import tempfile


FIELDS = ('stage', 'elapsed_s', 'interval_s', 'id', 'target_counts',
          'position_counts', 'velocity_raw', 'load_raw')


class RunSamples:
    def __init__(self, path):
        self.path = path
        self.first = True

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', dir=self.path.parent, delete=False,
        )
        self.stream.write('[\n')
        return self

    def writerow(self, row):
        sample = {key: None if value == '' else value for key, value in zip(FIELDS, row)}
        self._write(sample)

    def _write(self, sample):
        record = json.dumps(sample, allow_nan=False, separators=(',', ':'))
        self.stream.write(('' if self.first else ',\n') + record)
        self.first = False

    def flush(self):
        self.stream.flush()

    def __exit__(self, error_type, error, traceback):
        temporary = Path(self.stream.name)
        try:
            with self.stream:
                if error is not None:
                    stage = 'stopped' if isinstance(error, InterruptedError) else 'fault'
                    self._write({'stage': stage, 'reason': str(error)})
                self.stream.write('\n]\n')
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

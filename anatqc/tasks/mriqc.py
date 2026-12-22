import os
import logging
import anatqc.tasks as tasks
from executors.models import Job
from anatqc.bids import BIDS

logger = logging.getLogger(__name__)

class Task(tasks.BaseTask):
    def __init__(self, sub, ses, run, bids, outdir, tempdir=None, venv=None):
        self._sub = sub
        self._ses = ses
        self._run = run
        self._bids = bids
        super().__init__(outdir, tempdir, venv)

    def build(self):
        self._command = [
            'selfie',
            '--lock',
            '--output-file', self._prov,
            'mriqc',
            '--participant_label', self._sub.replace('sub-', ''),
        ]
        if self._ses:
            self._command.extend([
                '--session-id', self._ses.replace('ses-', '')
            ])
        self._command.extend([
            '--run-id', str(self._run),
            '--work-dir', self.workdir(),
            '--verbose-reports',
            '--float32',
            '--n_procs', '2',
            '--no-sub',
            self._bids,
            self._outdir,
            'participant'
        ])
        if self._venv:
            os.chdir(self._venv)
            self._command[:0] = ['mamba', 'run', '-p', self._venv]
        logdir = self.logdir()
        # copy json sidecar into output logs directory
        #sidecar = BIDS.sidecar_for_image(self._infile)
        #destination = os.path.join(logdir, os.path.basename(sidecar))
        #logger.debug('copying %s to %s', sidecar, destination)
        #shutil.copy2(sidecar, destination)
        # return job object
        logfile = os.path.join(logdir, 'anatqc-mriqc.log')
        self.job = Job(
            name='anatqc-mriqc',
            time='30',
            memory='4G',
            cpus=2,
            nodes=1,
            command=self._command,
            output=logfile,
            error=logfile
        )


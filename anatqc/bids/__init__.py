import os
import re
import sys
import glob
import json
import logging

logger = logging.getLogger(__name__)

# the split number within a vNav BIDS JSON sidecar filename
SPLIT = re.compile(r'_split-(\d+)_')

class BIDS(object):
    def __init__(self, base, sub, ses=None):
        self._base = base
        self._sub = sub
        self._ses = ses

    @staticmethod
    def basename(sub, mod, ses=None, acq=None, ce=None, rec=None, run=None, defacemask=False):
        # add sub (required)
        b = 'sub-' + sub.replace('sub-', '')
        if ses:
            b += '_ses-' + ses.replace('ses-', '')
        if acq:
            b += '_acq-' + acq.replace('acq-', '') 
        if ce:
            b += '_ce-' + ce.replace('ce-', '')
        if rec:
            b += '_rec-' + rec.replace('rec-', '')
        if run:
            b += '_run-' + str(run).replace('run-', '')
        if defacemask:
            b += '_mod-' + mod.replace('mod-', '')
            b += '_defacemask'
        else:
            b += '_' + mod.replace('mod-', '')
        return b
    
    @staticmethod
    def sidecar_for_image(image):
        base = re.sub(r'\..*$', '', image)
        return base + '.json'

    @staticmethod
    def first_split(sidecar):
        '''
        Return the vNav BIDS JSON sidecar carrying the lowest split number.

        A vNav series is split into one sidecar per navigator volume. The split
        numbers come from the DICOM series and do not start at any fixed value,
        so the first split is found by globbing for every split and ordering
        them numerically rather than by assuming where the numbering begins.

        :param sidecar: Un-split JSON sidecar path
        :type sidecar: str
        :returns: First split JSON sidecar path, or ``None`` when there is none
        :rtype: str
        '''
        dirname = os.path.dirname(sidecar)
        basename = os.path.basename(sidecar)
        root,ext = os.path.splitext(basename)
        # the split is inserted ahead of the trailing BIDS modality e.g.,
        # sub-X_ses-Y_run-1_T1vnav.json -> sub-X_ses-Y_run-1_split-15001_T1vnav.json
        prefix,sep,mod = root.rpartition('_')
        if not sep:
            logger.error('could not find a bids modality in %s', basename)
            return None
        pattern = os.path.join(
            glob.escape(dirname),
            f'{prefix}_split-*_{mod}{ext}'
        )
        logger.debug('globbing for vnav sidecars %s', pattern)
        splits = list()
        for match in glob.iglob(pattern):
            found = SPLIT.search(os.path.basename(match))
            if found:
                splits.append((int(found.group(1)), match))
        if not splits:
            logger.error('no vnav json sidecars found matching %s', pattern)
            return None
        splits.sort(key=lambda split: split[0])
        logger.debug('found %s vnav sidecar(s)', len(splits))
        number,sidecar = splits[0]
        logger.debug('using split %s sidecar %s', number, sidecar)
        return sidecar

    def derivatives_dir(self, name):
        parts = [
            self._sub
        ]
        if self._ses:
            parts.append(self._ses)
        return os.path.join(
            self._base,
            'derivatives',
            name,
            *parts
        )

    def raw_anat(self, mod, sourcedata=False, **kwargs):
        parts = [
            self._sub
        ]
        if self._ses:
            parts.append(self._ses)
        if sourcedata:
            dirname = os.path.join(self._base, 'sourcedata', *parts, 'anat')
        else:
            dirname = os.path.join(self._base, *parts, 'anat')
        acq = kwargs.get('acq', None)
        ce = kwargs.get('ce', None)
        rec = kwargs.get('rec', None)
        run = kwargs.get('run', None)
        brainmask = kwargs.get('brainmask', None)
        if acq:
            parts.append('acq-' + acq)
        if ce:
            parts.append('ce-' + ce)
        if rec:
            parts.append('rec-' + rec)
        if run:
            parts.append('run-' + str(run))
        if brainmask:
            parts.append('mod-' + mod + '_brainmask')
        else:
            parts.append(mod)
        basename = '_'.join(parts)
        return dirname, basename

    @staticmethod
    def parse(filename):
        result = {
            'filename': filename
        }
        # get extension
        match = re.match(r'^.*(.dicom|.json|.nii|.nii.gz)$', filename)
        result['ext'] = match.group(1) if match else None
        # get sub component
        match = re.match(r'^sub-([^\W_]+).*\.(dicom|json|nii|nii.gz)$', filename)
        result['sub'] = match.group(1) if match else None
        # get ses component
        match = re.match(r'.*_ses-([^\W_]+).*\.(dicom|json|nii|nii.gz)$', filename)
        result['ses'] = match.group(1) if match else None
        # get acq component
        match = re.match(r'.*_acq-([^\W_]+).*\.(dicom|json|nii|nii.gz)$', filename)
        result['acq'] = match.group(1) if match else None
        # get run component
        match = re.match(r'.*_run-(\d+).*\.(dicom|json|nii|nii.gz)$', filename)
        result['run'] = match.group(1) if match else None    
        # get rec component
        match = re.match(r'.*_rec-(\d+).*\.(dicom|json|nii|nii.gz)$', filename)
        result['rec'] = match.group(1) if match else None
        # get ce component
        match = re.match(r'.*_ce-(\d+).*\.(dicom|json|nii|nii.gz)$', filename)
        result['ce'] = match.group(1) if match else None
        # get defacemask component
        match = re.match(r'.*(_defacemask)\.(dicom|json|nii|nii.gz)$', filename)
        result['defacemask'] = True if match else None
        # get modality component
        if result['defacemask']:
            match = re.match(r'.*_mod-([^\W_]+)_defacemask\.(dicom|json|nii|nii.gz)$', filename)
            result['mod'] = match.group(1) if match else None
        else:
            match = re.match(r'.*_([^\W_]+)\.(dicom|json|nii|nii.gz)$', filename)
            result['mod'] = match.group(1) if match else None
        return result


import re
import json
import logging
import collections as col

logger = logging.getLogger(__name__)

# scan selection strategies accepted by find()
NOTE = 'note'
TYPE = 'type'
SELECTIONS = (NOTE, TYPE)

# how many scans to look back from a T1w scan to find its vNav
DEFAULT_VNAV_LOOKBACK = 2

# default XNAT scan type regular expressions used to refuse scans, note that
# T1w and vNav scans carry different scan types and so are matched separately
SCAN_TYPE_PATTERN = '^T1w_(MPRvNav|CSx6|MEMPR(_4e)?)$'
VNAV_SCAN_TYPE_PATTERN = '^T1w_vNavs$'

def find(ses, label, project=None, conf=None, selection=NOTE,
         scan_type_pattern=None, vnav_scan_type_pattern=None):
    '''
    Find T1w scans and their corresponding vNav scans within a MR Session.

    :param ses: Open yaxil session
    :type ses: :mod:`yaxil.Session`
    :param label: XNAT MR Session label
    :type label: str
    :param project: XNAT Project name
    :type project: str
    :param conf: AnatQC configuration
    :type conf: dict
    :param selection: Scan selection strategy, ``note`` or ``type``
    :type selection: str
    :param scan_type_pattern: T1w scan type regular expression
    :type scan_type_pattern: str
    :param vnav_scan_type_pattern: vNav scan type regular expression
    :type vnav_scan_type_pattern: str
    :returns: Tuple of ({run: {'anat': id, 'move': id}}, a mapping of refused
        XNAT scan number to XNAT scan type, and the XNAT subject label)
    :rtype: tuple
    '''
    if selection not in SELECTIONS:
        raise SelectionError(f'unknown scan selection "{selection}"')
    scans = sorted(ses.scans(label=label, project=project), key=_sortkey)
    logger.debug('found %s scan(s) in %s', len(scans), label)
    lookback = conf['anatqc'].get('vnav_lookback', DEFAULT_VNAV_LOOKBACK)
    if selection == TYPE:
        found = _find_by_type(scans, conf, lookback)
    else:
        found = _find_by_note(scans, conf, lookback)
    refused = _refused(
        scans,
        found,
        scan_type_pattern=scan_type_pattern,
        vnav_scan_type_pattern=vnav_scan_type_pattern
    )
    subject_label = scans[0]['subject_label'] if scans else None
    return found, refused, subject_label

def patterns(args, conf=None):
    '''
    Return the T1w and vNav XNAT scan type regular expressions requested by
    ``args``.

    A pattern supplied on the command line wins. Otherwise the pattern is
    derived from the configured scan types, which keeps the configuration file
    the single source of truth for the scan types a site acquires, and the
    module defaults are used only when no scan types are configured.

    :param args: Parsed command line arguments
    :param conf: AnatQC configuration
    :type conf: dict
    :returns: Tuple of the T1w and vNav regular expressions
    :rtype: tuple
    '''
    t1w = (
        getattr(args, 'scan_type_pattern', None)
        or _pattern_from_types(conf, 't1w')
        or SCAN_TYPE_PATTERN
    )
    vnav = (
        getattr(args, 'vnav_scan_type_pattern', None)
        or _pattern_from_types(conf, 'vnav')
        or VNAV_SCAN_TYPE_PATTERN
    )
    logger.debug('t1w scan type pattern "%s"', t1w)
    logger.debug('vnav scan type pattern "%s"', vnav)
    return t1w, vnav

def _pattern_from_types(conf, kind):
    '''
    Build a scan type regular expression from the configured scan types,
    matching case-insensitively to agree with :func:`_typematch`
    '''
    types = ((conf or {}).get('anatqc') or {}).get('types') or {}
    types = types.get(kind) or []
    types = [str(scantype).strip() for scantype in types]
    types = [scantype for scantype in types if scantype]
    if not types:
        return None
    alternation = '|'.join(re.escape(scantype) for scantype in types)
    return f'(?i)^({alternation})$'

def _refused(scans, found, scan_type_pattern=None, vnav_scan_type_pattern=None):
    '''
    Index the XNAT scans whose scan type matches neither the T1w nor the vNav
    scan type regular expression.

    A scan that was actually selected is never refused, so the configured scan
    notes and scan types always take precedence over the scan type patterns.
    '''
    expressions = col.OrderedDict([
        ('t1w', scan_type_pattern or SCAN_TYPE_PATTERN),
        ('vnav', vnav_scan_type_pattern or VNAV_SCAN_TYPE_PATTERN)
    ])
    regexes = dict()
    for kind,expr in expressions.items():
        try:
            regexes[kind] = re.compile(expr)
        except re.error as e:
            raise ScanTypeError(f'invalid {kind} scan type pattern "{expr}": {e}')
    selected = {
        str(scan_id)
        for scansr in found.values()
        for scan_id in scansr.values()
    }
    refused = dict()
    for scan in scans:
        scan_id = str(scan['id'])
        scan_type = scan['type'] or ''
        if scan_id in selected:
            continue
        if any(regex.search(scan_type) for regex in regexes.values()):
            continue
        refused[scan_id] = scan_type
        logger.debug(
            'refusing scan %s, scan type "%s" matches neither "%s" nor "%s"',
            scan_id,
            scan_type,
            expressions['t1w'],
            expressions['vnav']
        )
    if refused:
        logger.info(
            'refused %s scan(s) %s',
            len(refused),
            json.dumps(refused, indent=2)
        )
    return refused

def refused_scan(scan, refused):
    '''
    Return whether an explicitly requested XNAT scan number was refused
    because its XNAT scan type matched neither the T1w nor the vNav scan type
    regular expression. Refusing a scan is not an error, so this reports the
    refusal rather than raising.

    :param scan: XNAT scan number, or ``None``
    :type scan: str
    :param refused: Mapping of refused XNAT scan number to XNAT scan type
    :type refused: dict
    :returns: Whether the scan was refused
    :rtype: bool
    '''
    if scan is None:
        return False
    scan = str(scan).strip()
    if scan not in refused:
        return False
    logger.info(
        'refusing scan %s because its scan type "%s" is neither a T1w nor a '
        'vNav scan type',
        scan,
        refused[scan]
    )
    return True

def vnav_scan(scan, scans):
    '''
    Return whether an explicitly requested XNAT scan number is the vNav of a
    T1w scan.

    AnatQC runs on a T1w scan and looks back through the session for its vNav,
    so a vNav is not a valid entry point. Like a refused scan type, this is not
    an error, there is simply no work to do, so this reports the vNav rather
    than raising.

    :param scan: XNAT scan number, or ``None``
    :type scan: str
    :param scans: Mapping of ordinal run number to a mapping of modality to
        XNAT scan number e.g., ``{'1': {'anat': '6', 'move': '4'}}``
    :type scans: dict
    :returns: Whether the scan is a vNav scan
    :rtype: bool
    '''
    if scan is None:
        return False
    scan = str(scan).strip()
    for run,scansr in scans.items():
        if str(scansr.get('move') or '') != scan:
            continue
        anat = scansr.get('anat')
        logger.info(
            'refusing scan %s because it is the vNav of run %s, AnatQC runs '
            'on a T1w scan and looks back for its vNav%s',
            scan,
            run,
            f', try --scan {anat} or --run {run}' if anat else ''
        )
        return True
    return False

def resolve(scans, run=None, scan=None):
    '''
    Resolve an ordinal run number and an XNAT scan number from one or the
    other.

    Only a T1w scan number resolves. AnatQC runs on a T1w scan and looks back
    through the session for its vNav, never forward from a vNav, so a vNav scan
    number is not a valid entry point. Use :func:`vnav_scan` to report one
    before calling this.

    :param scans: Mapping of ordinal run number to a mapping of modality to
        XNAT scan number e.g., ``{'1': {'anat': '6', 'move': '4'}}``
    :type scans: dict
    :param run: Ordinal run number
    :type run: int
    :param scan: XNAT scan number
    :type scan: str
    :returns: Tuple of the ordinal run number and the modality to XNAT scan
        number mapping for that run
    :rtype: tuple
    '''
    if run is not None and scan is not None:
        raise ResolutionError('cannot supply both a run and a scan number')
    if run is None and scan is None:
        raise ResolutionError('must supply either a run or a scan number')
    if not scans:
        raise ResolutionError('no T1w scans were found')
    index = {int(key): value for key,value in scans.items()}
    if scan is not None:
        scan = str(scan).strip()
        matches = [
            key
            for key,value in index.items()
            if str(value.get('anat') or '') == scan
        ]
        if not matches:
            raise ResolutionError(
                f'scan {scan} is not among the T1w scans {_scan_ids(index)}'
            )
        if len(matches) > 1:
            raise ResolutionError(
                f'scan {scan} maps to more than one run {sorted(matches)}'
            )
        run = matches[0]
        logger.info('resolved scan=%s to run=%s', scan, run)
        return run, index[run]
    run = int(run)
    if run not in index:
        raise ResolutionError(
            f'run {run} is not among the T1w runs {sorted(index.keys())}'
        )
    scansr = index[run]
    if 'anat' not in scansr:
        raise ResolutionError(f'run {run} has no T1w scan')
    logger.info('resolved run=%s to scan=%s', run, scansr['anat'])
    return run, scansr

def _scan_ids(index):
    '''
    Return every T1w XNAT scan number within an index of runs, for error
    messages
    '''
    return sorted(
        (
            str(scansr['anat'])
            for scansr in index.values()
            if scansr.get('anat')
        ),
        key=_idkey
    )

def _idkey(scan_id):
    '''
    Sort XNAT scan numbers numerically where possible
    '''
    return (0, int(scan_id), '') if scan_id.isdigit() else (1, 0, scan_id)

def _find_by_note(scans, conf, lookback):
    '''
    Find scans by matching AnatQC hashtags against the XNAT scan note field.

    A hashtag with a numeric component links a T1w scan to its vNav by run
    number, for example ``#T1w_001`` and ``#T1w_MOVE_001``. A hashtag with no
    numeric component instead takes its run number from the order in which it
    appears within the session, and is linked to its vNav by looking back a
    fixed number of scans.
    '''
    tags = conf['anatqc']['tags']
    matches = [
        {
            'scan': scan,
            'anat': match(scan['note'] or '', tags['t1w']),
            'move': match(scan['note'] or '', tags['vnav'])
        }
        for scan in scans
    ]
    found = col.defaultdict(dict)
    claimed = dict()
    position = 0
    # numbered vNav hashtags carry their own run number
    for m in matches:
        if not m['move']:
            continue
        run = _run(m['move'])
        if run is None:
            continue
        scan = m['scan']
        logger.debug('scan %s note "%s" matched vnav run %s', scan['id'], scan['note'], run)
        _link(found, claimed, run, 'move', scan)
    # T1w hashtags carry their own run number, or take their order position
    for i, m in enumerate(matches):
        if not m['anat']:
            continue
        scan = m['scan']
        position += 1
        run = _run(m['anat'])
        if run is None:
            run = str(position)
            logger.debug(
                'scan %s note "%s" has no run number, using order position %s',
                scan['id'], scan['note'], run
            )
        logger.debug('scan %s note "%s" matched t1w run %s', scan['id'], scan['note'], run)
        _link(found, claimed, run, 'anat', scan)
        # an un-numbered vNav hashtag is linked by looking back
        if 'move' in found[run]:
            continue
        vnav = _lookback(matches, i, lookback, scan)
        if not vnav:
            continue
        if not vnav['move'] or _run(vnav['move']) is not None:
            logger.info(
                'scan %s back from t1w scan %s is not an un-numbered vnav, '
                'assuming no vnav', lookback, scan['id']
            )
            continue
        _link(found, claimed, run, 'move', vnav['scan'])
    return found

def _find_by_type(scans, conf, lookback):
    '''
    Find scans by matching configured scan types against the XNAT scan type
    field.

    Run numbers are assigned by the order in which the matching T1w scans
    appear within the session. A T1w scan is linked to its vNav by looking
    back a fixed number of scans and confirming that scan is also a configured
    vNav type, which allows T1w scans that have no vNav to be processed
    alongside those that do.
    '''
    types = conf['anatqc'].get('types') or {}
    t1w_types = types.get('t1w') or []
    vnav_types = types.get('vnav') or []
    if not t1w_types:
        raise SelectionError(
            'no anatqc:types:t1w scan types are configured, either add them '
            'to your configuration file or select your scans by note'
        )
    logger.debug('t1w types %s', t1w_types)
    logger.debug('vnav types %s', vnav_types)
    found = col.defaultdict(dict)
    claimed = dict()
    position = 0
    for i, scan in enumerate(scans):
        if not _typematch(scan['type'], t1w_types):
            continue
        position += 1
        run = str(position)
        logger.debug(
            'scan %s type "%s" matched t1w run %s',
            scan['id'], scan['type'], run
        )
        _link(found, claimed, run, 'anat', scan)
        if not vnav_types:
            continue
        vnav = _lookback(scans, i, lookback, scan)
        if not vnav:
            continue
        if not _typematch(vnav['type'], vnav_types):
            logger.info(
                'scan %s back from t1w scan %s is type "%s", assuming no vnav',
                lookback, scan['id'], vnav['type']
            )
            continue
        logger.debug(
            'scan %s type "%s" matched vnav run %s',
            vnav['id'], vnav['type'], run
        )
        _link(found, claimed, run, 'move', vnav)
    return found

def _lookback(scans, i, lookback, scan):
    '''
    Return the scan a fixed number of positions before index ``i``
    '''
    j = i - lookback
    if j < 0:
        logger.info(
            'there is no scan %s back from t1w scan %s, assuming no vnav',
            lookback, scan['id']
        )
        return None
    return scans[j]

def _link(found, claimed, run, kind, scan):
    '''
    Link a scan to a run, refusing to use the same scan twice
    '''
    key = (kind, scan['id'])
    if key in claimed:
        logger.warning(
            '%s scan %s is already linked to run %s, not linking it to run %s',
            kind, scan['id'], claimed[key], run
        )
        return
    if kind in found[run]:
        logger.warning(
            'run %s is already linked to %s scan %s, not linking %s scan %s',
            run, kind, found[run][kind], kind, scan['id']
        )
        return
    claimed[key] = run
    found[run][kind] = scan['id']

def _run(m):
    '''
    Pull the run number out of a matched AnatQC hashtag, or None when the
    hashtag has no numeric component
    '''
    run = m.group('run')
    if not run:
        return None
    digits = re.sub('[^0-9]', '', run)
    if not digits:
        return None
    return str(int(digits))

def _sortkey(scan):
    '''
    Sort scans into acquisition order by scan ID, numerically where possible
    '''
    sid = str(scan.get('id') or '')
    m = re.match(r'(\d+)', sid)
    if m:
        return (0, int(m.group(1)), sid)
    return (1, 0, sid)

def _typematch(value, types):
    '''
    Compare a XNAT scan type to configured scan types, exact and
    case-insensitive
    '''
    value = (value or '').strip().lower()
    if not value:
        return False
    for scantype in types:
        if value == str(scantype).strip().lower():
            return True
    return False

def match(note, patterns):
    for pattern in patterns:
        m = re.match(pattern, note, flags=re.IGNORECASE)
        if m:
            return m
    return None

class SelectionError(Exception):
    pass

class ResolutionError(Exception):
    pass

class ScanTypeError(Exception):
    pass

import os
import sys
import json
import yaml
import yaxil
import logging
import argparse as ap
import subprocess as sp
import anatqc.scans

logger = logging.getLogger(__name__)

def do(args):
    if args.insecure:
        logger.warning('disabling ssl certificate verification')
        yaxil.CHECK_CERTIFICATE = False

    # load authentication data and set environment variables for ArcGet.py
    auth = yaxil.auth2(
        args.xnat_alias,
        args.xnat_host,
        args.xnat_user,
        args.xnat_pass
    )
    os.environ['XNAT_HOST'] = auth.url
    os.environ['XNAT_USER'] = auth.username
    os.environ['XNAT_PASS'] = auth.password

    conf = yaml.safe_load(open(args.config))

    # query T1w and vNav scans from XNAT, refusing any scan whose scan type is
    # neither a T1w nor a vNav scan type
    scan_type_pattern,vnav_scan_type_pattern = anatqc.scans.patterns(args, conf)
    with yaxil.session(auth) as ses:
        scans,refused,_ = anatqc.scans.find(
            ses,
            args.label,
            project=args.project,
            conf=conf,
            selection=args.scan_selection,
            scan_type_pattern=scan_type_pattern,
            vnav_scan_type_pattern=vnav_scan_type_pattern
        )
    logger.info(json.dumps(scans, indent=2))

    # resolve --run to a scan number, or --scan to an ordinal run number, or
    # fall back to every T1w run if neither was supplied
    if args.run is not None or args.scan is not None:
        # a refused scan type or a vNav scan is not an error, there is just no
        # work to do
        if (anatqc.scans.refused_scan(args.scan, refused) or
                anatqc.scans.vnav_scan(args.scan, scans)):
            logger.info(
                'skipping scan %s of session %s, nothing will be '
                'downloaded, exiting without error',
                args.scan,
                args.label
            )
            return
        run,scansr = anatqc.scans.resolve(
            scans,
            run=args.run,
            scan=args.scan
        )
        args.run = run
        args.scan = scansr.get('anat')
        selected = {run: scansr}
    else:
        selected = scans

    for run,scansr in selected.items():
        if 'anat' in scansr:
            logger.info('getting anat run=%s, scan=%s', run, scansr['anat'])
            get_anat(args, auth, run, scansr['anat'], verbose=args.verbose)
        if 'move' in scansr:
            logger.info('getting move run=%s, scan=%s', run, scansr['move'])
            get_move(args, auth, run, scansr['move'], verbose=args.verbose)

def get_move(args, auth, run, scan, verbose=False):
    config = {
        'anat': {
            'T1vnav': [
                {
                    'run': int(run),
                    'scan': scan
                }
            ]
        }
    }
    config = yaml.safe_dump(config)
    cmd = [
        'ArcGet.py',
        '--label', args.label,
        '--output-dir', args.bids_dir,
        '--output-format', 'bids',
    ]
    if args.project:
        cmd.extend([
            '--project', args.project
        ])
    if args.insecure:
        cmd.extend([
            '--insecure'
        ])
    cmd.extend([
        '--config', '-'
    ])
    if verbose:
        cmd.append('--debug')
    logger.info(sp.list2cmdline(cmd))
    if not args.dry_run:
        sp.check_output(cmd, input=config.encode('utf-8'))
 
def get_anat(args, auth, run, scan, verbose=False):
    config = {
        'anat': {
            'T1w': [
                {
                    'run': int(run),
                    'scan': scan
                }
            ]
        }
    }
    config = yaml.safe_dump(config)
    cmd = [
        'ArcGet.py',
        '--label', args.label,
        '--output-dir', args.bids_dir,
        '--output-format', 'bids',
    ]
    if args.project:
        cmd.extend([
            '--project', args.project
        ])
    if args.insecure:
        cmd.extend([
            '--insecure'
        ])
    cmd.extend([
        '--config', '-'
    ])
    if verbose:
        cmd.append('--debug')
    logger.info(sp.list2cmdline(cmd))
    if not args.dry_run:
        sp.check_output(cmd, input=config.encode('utf-8'))



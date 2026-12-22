import os
import sys
import json
import yaml
import yaxil
import logging
import yaxil.bids
import argparse as ap
import subprocess as sp
import anatqc.cli.get
import anatqc.cli.process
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
        scans,refused,subject_label = anatqc.scans.find(
            ses,
            args.label,
            project=args.project,
            conf=conf,
            selection=args.scan_selection,
            scan_type_pattern=scan_type_pattern,
            vnav_scan_type_pattern=vnav_scan_type_pattern
        )

    logger.info(json.dumps(scans, indent=2))

    # a refused scan type or a vNav scan is not an error, there is just no work
    # to do
    if (anatqc.scans.refused_scan(args.scan, refused) or
            anatqc.scans.vnav_scan(args.scan, scans)):
        logger.info(
            'skipping scan %s of session %s, nothing will be downloaded '
            'or processed, exiting without error',
            args.scan,
            args.label
        )
        return

    # resolve --run to a scan number, or --scan to an ordinal run number
    run,scansr = anatqc.scans.resolve(
        scans,
        run=args.run,
        scan=args.scan
    )
    args.run = run
    args.scan = scansr.get('anat')
    selected = {run: scansr}

    for run,scansr in selected.items():
        if 'anat' in scansr:
            logger.info('getting anat run=%s, scan=%s', run, scansr['anat'])
            anatqc.cli.get.get_anat(args, auth, run, scansr['anat'], verbose=args.verbose)
        if 'move' in scansr:
            logger.info('getting move run=%s, scan=%s', run, scansr['move'])
            anatqc.cli.get.get_move(args, auth, run, scansr['move'], verbose=args.verbose)
        args.run = int(run)
        bids_ses_label = yaxil.bids.legal.sub('', args.label)
        bids_sub_label = yaxil.bids.legal.sub('', subject_label)
        args.sub = 'sub-' + bids_sub_label
        args.ses = 'ses-' + bids_ses_label
        logger.debug('sub=%s, ses=%s', args.sub, args.ses)
        anatqc.cli.process.do(args)


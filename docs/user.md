# Users Guide

## Running AnatQC
While you are welcome to install AnatQC and all of its dependencies manually, 
using one of the [prebuilt containers][Container download] is the most reliable 
way to run AnatQC. The remainder of this section will assume that you are 
running AnatQC using an [Apptainer/Singularity][Apptainer] container.

### Modes
AnatQC is broken up into three modes: [get][], [process][], and [tandem][].

#### get
If you have followed the [Tagging your scans][] section, the `get` mode can be 
used to automatically download your [T1w][] and optional [vNav][] scans from 
your [XNAT][] installation, and seamlessly convert them to [BIDS][]

```bash
singularity run -c --pwd /sw/apps/anatqc anatqc.sif \
    tandem \
    --xnat-alias ${XNAT}
    --label ${XNAT_SESSION_LABEL}
    --run ${RUN}
    --bids-dir ${BIDS_DIR}
```

#### process
The `process` mode will run AnatQC on a specific [T1w][] and optional [vNav][]
scan from a [BIDS][] directory. You are only responsible for leading AnatQC to 
your data by supplying the [BIDS][] root directory `--bids-dir`, subject `--sub`, 
session `--ses`, and run `--run`

!!! note "XNAT upload is optional"
    If you are not interested in uploading the final results to your [XNAT][] 
    installation, you may omit the `--xnat-alias` and `--xnat-upload` 
    arguments.

```bash
singularity run -c --pwd /sw/apps/t2qc anatqc.sif \
    process \
    --sub ${BIDS_SUBJECT} \
    --ses ${BIDS_SESSION} \
    --run ${BIDS_RUN} \
    --bids-dir ${BIDS_DIR} \ 
    --xnat-alias ${XNAT} \
    --xnat-upload
```

#### tandem
The `tandem` mode simply runs the [get][] and [process][] modes in tandem

!!! note "XNAT upload is optional"
    If you are not interested in uploading the final results to your [XNAT][] 
    installation, you may omit the `--xnat-alias` and `--xnat-upload` 
    arguments.


```bash
singularity run -c --pwd /sw/apps/anatqc anatqc.sif \
    tandem \
    --xnat-alias ${XNAT}
    --label ${XNAT_SESSION_LABEL}
    --run ${RUN}
    --bids-dir ${BIDS_DIR}
    --xnat-upload
```

### Configuration file
AnatQC ships with a default configuration file that defines the scan notes and 
scan types it should look for, how far back to look for a [vNav][], and the 
expected [vNav][] acquisition counts for each protocol. Under most 
circumstances you will not need to touch it.

To use your own, pass `--config`. Note that `--config` is a top level argument, 
so it belongs *before* the mode

```bash
singularity run -c --pwd /sw/apps/anatqc -B ${MY_CONFIG}:/tmp/anatqc.yaml anatqc.sif \
    --config /tmp/anatqc.yaml \
    tandem \
    --label ${XNAT_SESSION_LABEL} \
    --bids-dir ${BIDS_DIR}
```

The sections referenced by this guide are shown below

```yaml
anatqc:
  # how many scans to look back from a T1w scan to find its vNav
  vnav_lookback: 2
  # hashtags matched against the XNAT scan note field
  tags:
    t1w:
      - .*(^|\s)#t1w(?P<run>_\d+)?(\s|$).*
    vnav:
      - .*(^|\s)#t1w_move(?P<run>_\d+)?(\s|$).*
  # scan types matched against the XNAT scan type field
  types:
    t1w:
      - T1w_MPRvNav
    vnav:
      - T1w_vNavs
```

## XNAT Integration
### Finding your scans
The [get][] mode of AnatQC is able to pull your data down from an [XNAT][] 
installation and convert the data directly to [BIDS][]. For this to work, AnatQC 
must have a way to automatically find your [T1w][] and optional [vNav][] scans.

AnatQC can find your scans in one of two ways, which you choose with the 
`--scan-selection` argument

| `--scan-selection` | AnatQC looks at           | See                            |
|--------------------|---------------------------|--------------------------------|
| `note` (default)   | the XNAT scan note field  | [Tagging your scans][]         |
| `type`             | the XNAT scan type field  | [Typing your scans][]          |

### Tagging your scans
This is the default behavior, selected with `--scan-selection note`.

To identify your [T1w][] and [vNav][] scans, you must enter special *tags* into
the note fields for those scans within [XNAT][]. You can add notes using the 
`Edit` button located within the `Actions` box on the MR Session report screen, 
or automate this using the [XNAT Scans API][]. The screenshot below shows a MR 
Session report page with populated notes

![XNAT Scan Note](images/xnat-scan-notes.png)

Below are more examples of MRI series descriptions and their corresponding notes
 
| Scan Type   | Series Description         | Note                                             |
|-------------|----------------------------|--------------------------------------------------|
| `T1w`       | `ABCD_T1w_MPR_vNav`        | `#T1w_001, #T1w_002, ..., #T1w_N`                |
| `vNav`      | `ABCD_T1w_MPR_vNav_setter` | `#T1w_MOVE_001, #T1w_MOVE_002, ..., #T1w_MOVE_N` |

#### Linking a `T1w` to its corresponding `vNav`
If your tags carry a numeric component, that number *is* the run number, and it 
is what links a `T1w` scan to its `vNav`. For example, a `vNav` scan tagged 
`#T1w_MOVE_001` corresponds to the `T1w` scan tagged `#T1w_001`

| Note on `T1w` scan | Note on `vNav` scan | run |
|--------------------|---------------------|-----|
| `#T1w_001`         | `#T1w_MOVE_001`     | 1   |
| `#T1w_002`         | `#T1w_MOVE_002`     | 2   |
| `#T1w_999`         | `#T1w_MOVE_999`     | 999 |

If your tags have *no* numeric component, AnatQC assigns run numbers by the 
order in which the tagged scans appear within the session. The first `#T1w` 
scan becomes run `1`, the second becomes run `2`, and so on. Because there is 
no number to link them, an un-numbered `#T1w_MOVE` is instead linked to its 
`T1w` by [looking back][] through the session

| Note on `T1w` scan   | Note on `vNav` scan  | run |
|----------------------|----------------------|-----|
| first `#T1w`         | `#T1w_MOVE`          | 1   |
| second `#T1w`        | `#T1w_MOVE`          | 2   |

### Typing your scans
Selected with `--scan-selection type`, this behavior ignores the scan note 
field entirely and matches the XNAT scan *type* field instead. If your scan 
types are already set consistently, there is nothing to tag by hand.

The scan types that AnatQC should treat as a `T1w` or a `vNav` are listed in 
the [configuration file][], and you are expected to edit them to match your own 
protocol. Matching is exact, though it ignores letter case

```yaml
anatqc:
  types:
    t1w:
      - T1w_MPRvNav
    vnav:
      - T1w_vNavs
```

Run numbers are assigned by the order in which the matching `T1w` scans appear 
within the session, exactly as they are for un-numbered tags, and each `T1w` is 
linked to its `vNav` by [looking back][] through the session.

You may list as many scan types as you like under `t1w`. This is useful when a 
session contains several flavors of `T1w` scan, only some of which have a 
`vNav`. In the session below, runs `1` through `3` are processed without a 
`vNav` and run `4` is processed with one

| Scan | Scan Type      | AnatQC                   |
|------|----------------|--------------------------|
| 2    | `T1w_MEMPR`    | `T1w`, run 1             |
| 3    | `T1w_CSx6`     | `T1w`, run 2             |
| 4    | `T1w_MEMPR_4e` | `T1w`, run 3             |
| 6    | `T1w_vNavs`    | `vNav` for run 4         |
| 7    | `Localizer`    | ignored                  |
| 8    | `T1w_MPRvNav`  | `T1w`, run 4             |

### Looking back for a `vNav`
When there is no run number to link a `T1w` scan to its `vNav`, AnatQC looks 
back a fixed number of scans from the `T1w` scan. If the scan it lands on is 
also a `vNav`, the two are linked. If it is not, the `T1w` scan is processed 
without a `vNav`.

AnatQC looks back two scans by default, which suits a Siemens vNav protocol 
where the navigator series is followed by a derived series and then the `T1w` 
itself. If your protocol is laid out differently, change `vnav_lookback` in the 
[configuration file][]

```yaml
anatqc:
  vnav_lookback: 2
```

!!! note "Numbered tags are not affected"
    A tag with a numeric component always links by run number, never by 
    looking back. If you have been using numbered tags such as `#T1w_001` and 
    `#T1w_MOVE_001`, `vnav_lookback` has no effect on your data.

AnatQC only ever looks backward. It runs on a `T1w` scan and reaches back for 
that scan's `vNav`, so a `vNav` is not something you can point AnatQC at. If 
you select a `vNav` scan, AnatQC reports that it is a `vNav`, and exits without 
doing any work and without an error. Select the `T1w` scan instead and its 
`vNav` will be picked up along with it.

### Running the pipeline
To launch the AnatQC pipeline from within XNAT, you should use the 
`Run Containers > anatqc-session` button located within the `Actions` box on 
the MR Session report page

!!! question "I don't see the `Run Containers` menu"
    If you don’t see the Run Containers menu, please refer to 
    [Setting up the container][].

![XNAT Run Container](images/xnat-run-button.png)

This should bring up a small dialog with several configurable options. You will 
find an overview of each setting under [Container launch settings][] below.

![XNAT Container Form](images/xnat-container-form.png)

#### Container launch settings
##### run
This should be set to the integer value of the scan you wish to process. If
there's a corresponding `MOVE` scan, that scan will also be processed

| T1w scan   | run |
|------------|-----|
| `#T1w_001` | 1   |
| `#T1w_002` | 2   |
| `#T1w_999` | 999 |

If you are [typing your scans][Typing your scans] rather than tagging them, or 
your tags carry no numeric component, `run` refers to the order in which the 
`T1w` scans appear within the session instead, starting at `1`.

##### subtasks
You can use `subtasks` to enable and disable various processing stages of 
AnatQC. Under most circumstances, you will want to leave this field set to its
default

```text
morph mriqc vnav
```

##### fslicense
The `fslicense` field should be populated with the base64-encoded contents of 
your [FreeSurfer license][] file. If your license file is on a Linux or macOS 
machine, you can use the `openssl` command to encode the contents

```bash
openssl base64 < license.txt
```

You can also use the `base64` command, if that command happens to be installed

```bash
base64 license.txt
```

### Understanding the report page
The following section will break down each section of the AnatQC report page.

![XNAT AQC Home](images/xnat-aqc-home.png)

#### Left pane
The left pane is broken up into several sections. Each section will be described
below.

##### Summary
The `Summary` section orients the user to the MR Session they're currently 
looking at, in addition to various processing details

![XNAT Left AQC Summary](images/xnat-aqc-left-summary.png)

| Key            | Description           | 
|----------------|-----------------------|
| MR Session     | MR Session label      |
| Date Processed | Processing date       |
| T1w scan       | T1-weighted scan used |
| vNav scan      | vNav setter scan used | 

##### QC Metrics
The `QC Metrics` section displays important quality control metrics computed 
*over the entire volume*

![XNAT AQC QC Metrics](images/xnat-aqc-left-qcmetrics.png)

| Metric       | From           | Description                                       |
|--------------|----------------|---------------------------------------------------|
| [SNR Tot][]  | [MRIQC][]      | Signal-to-noise ratio                             |   
| [EFC][]      | [MRIQC][]      | [Entropy Focus Criterion][]                       |
| [FWHM Avg][] | [MRIQC][]      | FWHM of spatial distribution of voxel intensities |
| [GM SNR][]   | [MRIQC][]      | Gray matter signal-to-noise ratio                 |
| WM SNR       | [FreeSurfer][] | White matter signal-to-noise ratio                |
| CNR          | [FreeSurfer][] | Contrast-to-noise ratio                           |

##### Hemispheres
The `Hemispheres` section displays quality control metrics computed 
*over each hemisphere*

![XNAT AQC Left Hemis](images/xnat-aqc-left-hemis.png)

| Metric          | From           | Description                                                 | 
|-----------------|----------------|-------------------------------------------------------------|
| [Euler Holes][] | [FreeSurfer][] | Estimate of the number of surface defects                   |
| CNR             | [FreeSurfer][] | Global contrast-to-noise ratio                              |
| G/W CNR         | [FreeSurfer][] | Gray and white matter contrast-to-noise ratio               |
| G/CSF CNR       | [FreeSurfer][] | Gray matter and cerebrospinal fluid contrast-to-noise ratio |

##### vNav
The `vNav` section displays vNav-specific quality control metrics. This section
will only appear if a vNav scan was detected and processed

![XNAT AQC Left vNav](images/xnat-aqc-left-vnav.png)

| Metric           | Description                                                         |
|------------------|---------------------------------------------------------------------|
| Settings         | Minimum and maximum number of navigators configured by the protocol |
| Motion Score RMS | Root mean square of motion scores                                   |
| Motion Score Max | Maximum motion score                                                |
| vNav Acq         | Total number of navigators collected                                |
| Failed           | `yes` or `no` if a vNav failure was detected                        |

##### Files
The `Files` section contains the most commonly requested files. Clicking on any 
of these files will display the file in the browser

![XNAT AQC Left Files](images/xnat-aqc-left-files.png)

| File                   | Description                                    |
|------------------------|------------------------------------------------|
| T1w axial              | T1-weighted image, axial plane                 |
| Surfaces axial         | [FreeSurfer][] surface boundaries, axial plane |
| Segmentation axial     | [FreeSurfer][] segmentations, axial plane      |
| Brainmask axial        | [FreeSurfer][] brain mask, axial plane         |
| vNav Motion Scores RMS | vNav motion scores RMS plot                    |
| Cortical Laterality    | Cortical region volume laterality plot         |
| Subcortical Laterality | Subcortical region volume laterality plot      |
| [MRIQC][] Report       | [MRIQC][] HTML report                          |

#### Tabs
To the right of the left pane, you'll find a tabbed container. The following 
section explains the contents of each tab.

##### Images
The `Images` tab displays mosaic views of the T1-weighted image,
[FreeSurfer][] surface boundaries, [FreeSurfer][] segmentations, and 
a plot of the vNav RMS motion scores

![XNAT AQC Images Tab](images/xnat-aqc-images-tab.png)

Clicking on any image within the `Images` tab should display a larger version of 
the image within the browser.

!!! question "How are these images created?"
    AnatQC automatically crops and centers each brain slice for improved 
    visibility. For this reason, some slices will often appear larger than 
    their actual size.

![XNAT AQC Surf](images/xnat-aqc-surf.png)

##### MRIQC Report tab
The `MRIQC Report` tab displays the full downstream MRIQC HTML report

![XNAT AQC MRIQC Report](images/xnat-aqc-mriqc-tab.png)

##### MRIQC IQMs
The `MRIQC IQMs` tab displays all of the MRIQC [Image Quality Metrics][] in a
convenient tabular format. These metrics can also be found within the MRIQC HTML 
Report

![XNAT AQC IQMs](images/xnat-aqc-iqms-tab.png)

##### All Stored Files
The `All Stored Files` tab contains a list of every file stored by AnatQC.
Clicking on any of these files will download the file

![XNAT AQC All Stored Files](images/xnat-aqc-files-tab.png)

| File                            | Description                                |
|---------------------------------|--------------------------------------------|
| `*_AQC_T1w_axial.png`           | T1-weighted image, axial plane             |
| `*_AQC_aseg_axial.png`          | FreeSurfer segmentations, axial plane      |
| `*_AQC_brainmask_axial.png`     | FreeSurfer brain mask image, axial plane   |                    
| `*_AQC_surface_axial.png`       | FreeSurfer surface boundaries, axial plane |
| `*_AQC_aparc_laterality.png`    | FreeSurfer parcellation laterality plot    |
| `*_AQC_aseg_laterality.png`     | FreeSurfer segmentation laterality plot    |
| `*_AQC_mriqc.html`              | MRIQC HTML report                          |
| `*_AQC_freesurfer.tar.gz`       | FreeSurfer results                         |
| `*_AQC_vNav_Motion.json`        | vNav processing output                     |
| `*_AQC_vNavMotionScoresMax.png` | vNav motion max plot                       |
| `*_AQC_vNavMotionScoresRMS.png` | vNav motion RMS plot                       |


[T1w]: https://tinyurl.com/hhru8ytz
[vNav]: https://doi.org/10.1002/mrm.23228
[XNAT]: https://doi.org/10.1385/NI:5:1:11
[Setting up the container]: ../admin/#setting-up-the-container
[FreeSurfer]: https://doi.org/10.1016/j.neuroimage.2012.01.021
[FreeSurfer license]: https://surfer.nmr.mgh.harvard.edu/registration.html
[MRIQC]: https://doi.org/10.1371/journal.pone.0184661
[SNR Tot]: https://mriqc.readthedocs.io/en/latest/iqms/t1w.html
[EFC]: https://mriqc.readthedocs.io/en/latest/iqms/t1w.html
[Entropy Focus Criterion]: http://dx.doi.org/10.1109/42.650886
[FWHM Avg]: https://mriqc.readthedocs.io/en/latest/iqms/t1w.html
[GM SNR]: https://mriqc.readthedocs.io/en/latest/iqms/t1w.html
[Euler Holes]: https://surfer.nmr.mgh.harvard.edu/fswiki/mris_euler_number
[Image Quality Metrics]: https://mriqc.readthedocs.io/en/latest/iqms/t1w.html
[Container launch settings]: #container-launch-settings
[BIDS]: https://bids-specification.readthedocs.io/en/stable/
[XNAT Scans API]: https://wiki.xnat.org/xnat-api/image-session-scans-api
[Apptainer]: https://apptainer.org/
[Tagging your scans]: #tagging-your-scans
[Typing your scans]: #typing-your-scans
[looking back]: #looking-back-for-a-vnav
[configuration file]: #configuration-file
[Container download]: ../admin#downloading-the-container
[get]: #get
[process]: #process
[tandem]: #tandem

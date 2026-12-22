FROM nipreps/mriqc:26.1.1

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
                    binutils \
                    bzip2 \
                    ca-certificates \
                    curl \
                    unzip && \
    apt-get clean && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# Some baseline tools; bc is needed for FreeSurfer, so don't drop it
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
                    bc \
                    ca-certificates \
                    curl \
                    libgomp1 \
                    libquadmath0 \
                    libopenblas0-openmp \
                    lsb-release \
                    netbase \
                    perl \
                    tcsh \
                    xvfb && \
    apt-get clean && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# FreeSurfer 7.3.2
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
                    libfontconfig \
                    libxcb-xinput0 \
                    libxcb-xinerama0 \
                    libxcb-cursor0 \
                    libxkbcommon-x11-0 \
                    libxcb-icccm4 \
                    libxcb-image0 \
                    libxcb-keysyms1 \
                    libxcb-randr0 \
                    libxcb-render-util0 \
                    libxcb-shape0 \
                    libglu1-mesa \
                    libxcb-xkb1 \
                    libxrender1 \
                    libglib2.0-0 \
                    libgomp1 && \
    apt-get clean && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

COPY docker/files/freesurfer7.3.2-exclude.txt /usr/local/etc/freesurfer7.3.2-exclude.txt
RUN curl -sSL https://surfer.nmr.mgh.harvard.edu/pub/dist/freesurfer/7.3.2/freesurfer-linux-ubuntu22_amd64-7.3.2.tar.gz \
     | tar zxv --no-same-owner -C /opt --exclude-from=/usr/local/etc/freesurfer7.3.2-exclude.txt
RUN ldconfig

# Simulate SetUpFreeSurfer.sh
ENV OS="Linux" \
    FS_OVERRIDE=0 \
    FIX_VERTEX_AREA="" \
    FSF_OUTPUT_FORMAT="nii.gz" \
    FREESURFER_HOME="/opt/freesurfer"
ENV SUBJECTS_DIR="$FREESURFER_HOME/subjects" \
    FUNCTIONALS_DIR="$FREESURFER_HOME/sessions" \
    MNI_DIR="$FREESURFER_HOME/mni" \
    LOCAL_DIR="$FREESURFER_HOME/local" \
    MINC_BIN_DIR="$FREESURFER_HOME/mni/bin" \
    MINC_LIB_DIR="$FREESURFER_HOME/mni/lib" \
    MNI_DATAPATH="$FREESURFER_HOME/mni/data" \
    QT_QPA_PLATFORM_PLUGIN_PATH="$FREESURFER_HOME/lib/qt/plugins/platforms"
ENV PERL5LIB="$MINC_LIB_DIR/perl5/5.8.5" \
    MNI_PERL5LIB="$MINC_LIB_DIR/perl5/5.8.5" \
    PATH="$FREESURFER_HOME/bin:$FREESURFER_HOME/tktools:$MINC_BIN_DIR:$PATH"

# install miniforge
ARG MFG_PREFIX="/sw/miniforge"
WORKDIR /tmp
RUN --mount=type=cache,target=/dl,sharing=locked \
  if [ ! -s "/dl/miniforge-$(uname -m).sh" ]; then \
    curl -fsSL -o "/dl/miniforge-$(uname -m).sh.part" \
     "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-$(uname -m).sh" && \
    mv "/dl/miniforge-$(uname -m).sh.part" "/dl/miniforge-$(uname -m).sh"; \
  fi && \
  bash "/dl/miniforge-$(uname -m).sh" -b -p "${MFG_PREFIX}"
ENV PATH="${MFG_PREFIX}/bin:${PATH}"
RUN conda install -y -n base mamba

# install anatqc
ARG AQC_PREFIX="/sw/apps/anatqc"
ARG AQC_ENV_PREFIX="${AQC_PREFIX}/.venv"
RUN mkdir -p "${AQC_PREFIX}"
COPY . "${AQC_PREFIX}"
WORKDIR "${AQC_PREFIX}"
RUN ln -s /usr/lib/os-release /etc/system-release
RUN mamba create -y -p "${AQC_ENV_PREFIX}" python=3.13
RUN mamba run -p "${AQC_ENV_PREFIX}" pip install dcm2niix .

# anatqc environment
ENV PATH="${AQC_PREFIX}/.venv/bin:${PATH}"

ENTRYPOINT ["anatQC.py"]

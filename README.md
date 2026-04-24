# Event Data Compiler (EDC)

An automated tool for compiling and quality-controlling long-term, event-based rainfall-runoff data. EDC converts continuous rainfall and runoff time-series into individual storm events suitable for hydrological analysis and event-based modeling.

## Overview

Field instruments record rainfall and runoff as continuous time-series, but event-based hydrological models (e.g., KINEROS2, RHEM) require data organized into discrete storm events. Manually aligning rainfall and runoff records is time-consuming, subjective, and error-prone — especially for long-term datasets spanning decades.

EDC automates this process by:
- Retrieving and aggregating runoff segments into independent runoff events
- Matching rainfall (and optionally sediment and soil moisture) records to each runoff event
- Flagging suspicious events with quality control indicators
- Generating hyetographs, hydrographs, summary tables, and model-ready input files

## Outputs

- **Summary table** with event timestamps, total rainfall/runoff, peak rates, and runoff ratios
- **Hyetograph/hydrograph plots** for each event with quality flags visualized
- **Scatter plots and box plots** for outlier detection
- **RHEM precipitation input files** for each event
- **Quality control flags**


## Requirements

- see requirements.txt


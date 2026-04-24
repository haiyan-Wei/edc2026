"""
    Modules to plot hydrograph and hyetograph

    Note:
        If number of gauges is greater than 3, hyetographs may look busy.
        Using 2 panel figure (with accu. rainfall and runoff rate) can improve the look.
        Also, try plot lines without marker helps.
    """

import os
import glob
import shutil
import logging
import numpy as np
import matplotlib.pyplot as plt
import utils as cfs
from glob import glob1
import matplotlib
matplotlib.use('Agg')

greyText = '#3f3f3f'
labelSize, tickSize, legendSize, titleSize, msize = 18, 16, 18, 22, 10
plt.rcParams['font.family'] = 'Arial'


def plot_hyeto_hydro(flume, df, df_rain, df_runoff):

    logging.info(f'\n\n===== Plot hyetographs and hydrographs =====\n')

    for event in df.event:
        df_rain_ = df_rain[df_rain.event==event]
        df_run_ = df_runoff[df_runoff.event==event]
        df_rain_.to_csv(f'hyeto_hydro_graphs/{event}_rainfall.csv')
        df_run_.to_csv(f'hyeto_hydro_graphs/{event}_runoff.csv')
        try:
            DAP_runoffVolume = df[df.event==event].obsRunoff.values[0]
            if DAP_runoffVolume > 0.003:
                print(f'plot hydrograph and hyetograph for event {event}')
                plot_hyeto_hydro_3panels_upto3gauges(flume, event, df_rain_, df_run_, DAP_runoffVolume)
        except:
            logging.info(f'no graph for event {event}')


def plot_hyeto_hydro_3panels_upto3gauges(flume, event, df_rain, df_run, runVDAP):

    xmin, xlim, hrticks = get_xlim_hrticks(df_rain, df_run)
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(20, 14), sharex=True)

    ax1.set_title(f'Flume {flume}, Event {event}', fontsize=titleSize,
                  fontweight='bold', color=greyText)
    if len(df_rain) > 0:
        for gauge, col in zip(df_rain.gauge.unique(), ['g', 'k', 'gold']):
            df_ = df_rain.loc[df_rain.gauge==gauge, :]
            label = f'gauge {gauge}, total rainfall={df_.accDepth.max():.2f}mm'
            ax1.plot(df_.elapsedTime, df_.accDepth, '-o',
                     markersize=msize,label=label, color=col)
            ax1.plot(df_[df_.intensityCode_a>0].elapsedTime,
                        df_[df_.intensityCode_a>0].accDepth, '*',
                        markersize=msize+3, label='estimated rain', color='r')
            ax1.plot(df_[df_.rainCode>0].elapsedTime,
                     df_[df_.rainCode>0].accDepth, '*',
                     markersize=msize+3, label='estimated rain', color='r')
        get_plt(ax1, True, '', 'Acc. Rainfall (mm)', xmin, xlim, hrticks)


    if len(df_rain) > 0:
        for gauge, col in zip(df_rain.gauge.unique(), ['g', 'k', 'gold']):
            df_ = df_rain.loc[df_rain.gauge==gauge, :]
            label = f'gauge {gauge}, total rainfall={df_.accDepth.max():.2f}mm'
            ax2.plot(df_.elapsedTime, df_.rainRate, '-o',
                     markersize=msize,label=label, color=col)
            ax2.plot(df_[df_.intensityCode_a>0].elapsedTime,
                     df_[df_.intensityCode_a>0].rainRate, '*',
                        markersize=msize+3, label='estimated rain', color='r')
            ax2.plot(df_[df_.rainCode>0].elapsedTime,
                    df_[df_.rainCode>0].rainRate, '*',
                    markersize=msize+3, label='estimated rain', color='r')
        get_plt(ax2, True, '', 'Rainfall Rate (mm/hr)', xmin, xlim, hrticks)

    # get total runoff volume calculated from runoff rates
    # this could be different from runoffRate_DAP because different methods
    # it was used in "label" to compare with runVDAP
    # it was removed from "label" now because including obsRunoff could be misleading
    # obsRunoff = df_run.accDepth.max()
    # label = f'Total Runoff: Cal:{obsRunoff:.2f}/DAP:{runVDAP:.2f}mm'

    label = f'Total Runoff: {runVDAP:.2f}mm'
    if len(df_run) > 0:
        ax3.plot(df_run.elapsedTime, df_run.runoffRate_DAP, '-o',
                 label=label, color='b', markersize=7)
        if sum(df_run.runCode)>0:
            ax3.plot(df_run[df_run.runCode>0].elapsedTime,
                     df_run[df_run.runCode>0].runoffRate_DAP, '*',
                     markersize=msize+3, label='estimated runoff', color='r')
        get_plt(ax3, True, 'Time (min)', 'Runoff Rate (mm/hr)', xmin, xlim, hrticks)
    else:
        ax3.text(0.1, 0.8,
                (f'No runoff rates. Total Runoff: '
                 f'{runVDAP:.2f}mm'), color=greyText, fontsize=labelSize)

    
    legend_without_duplicate_labels(ax1)
    legend_without_duplicate_labels(ax2)
    legend_without_duplicate_labels(ax3)
    plt.tight_layout()
    figname = f'hyeto_hydro_graphs/{event}.png'
    plt.savefig(figname, transparent=True)
    plt.close(fig)


def get_xlim_hrticks(df_rain, df_run):

    if (len(df_rain) > 0) & (len(df_run)>0):
        xlim = max(df_rain.elapsedTime.max(), df_run.elapsedTime.max())
        xmin = min(-5, df_run.elapsedTime.min())
    elif len(df_rain) > 0:
        xlim = df_rain.elapsedTime.max()
        xmin = -5
    elif len(df_run) > 0:
        xlim = df_run.elapsedTime.max()
        xmin = min(-5, df_run.elapsedTime.min())


    if xlim > 360:
        hrticks = np.arange(0, xlim, 60)
    elif xlim> 60:
        hrticks = np.arange(0, xlim, 30)
    else:
        hrticks = np.arange(0, xlim, 10)

    return xmin*1.05, xlim*1.05, hrticks


def get_plt(ax, lgflag, xlable, ylabel, xmin, xmax, hrticks):
    # Set x-axis limits and ticks
    ax.set_xlim([xmin, xmax])
    ax.set_xticks(hrticks)
    ax.tick_params(axis='x', labelsize=tickSize)
    ax.tick_params(axis='y', labelsize=tickSize)

    # Labels
    ax.set_xlabel(xlable, fontsize=labelSize, fontweight='bold', color=greyText)
    ax.set_ylabel(ylabel, fontsize=labelSize, fontweight='bold', color=greyText)

    # Legend if requested
    if lgflag:
        ax.legend(frameon=False, fontsize=legendSize)

    # Disable minor ticks
    ax.minorticks_off()


def group_hydrographs(df):

    """
    enter hyeto_hydro_graphs_bygroup and group by flags
    based on the flags in df:
    copy figures from hyeto_hydro_graphs into hyeto_hydro_graphs_bygroup """

    print('group hydrographs and hyetographs by flags')

    if os.path.exists('hyeto_hydro_graphs_bygroup'):
        shutil.rmtree('hyeto_hydro_graphs_bygroup')
    cfs.create_dirs(['hyeto_hydro_graphs_bygroup'])        
    for graph in glob1('hyeto_hydro_graphs', '*.png'):
        shutil.copy(f'hyeto_hydro_graphs/{graph}', f'hyeto_hydro_graphs_bygroup/{graph}')
    os.chdir('hyeto_hydro_graphs_bygroup')
    cfs.create_dirs(['unflagged_events'])

    # flagged_events are events assigned with any of the flags
    flagged_events = []
    # exclusive_flags for events can't be used for simulation and calibration
    exclusive_flags = ['noRainFlag', 'lowRainFlag', 'lowRunFlag', 'ratioFlag']

    def move_fig(df, exclusive_events, flags, newFolder):
        cfs.create_dirs([newFolder])
        flagged_events = []
        for flag in flags:
            for event in df.loc[df[flag] >= 1, 'event']:
                # no graph if norain and norunrate
                if os.path.exists(f'{event}.png'):
                    # move fig to assigned folder if exclusive_flags
                    if flag in exclusive_flags:
                        shutil.copy(f'{event}.png', f'{newFolder}/{event}.png')
                    # only move fig if event does not have an exclusive flag(s)
                    if (flag not in exclusive_flags) & (event not in exclusive_events):
                            shutil.copy(f'{event}.png', f'{newFolder}/{event}.png')

                flagged_events.append(event)

        return flagged_events


    # exclusive events
    flagged_events.append(move_fig(df, [], ['noRainFlag', 'lowRainFlag'], '1_noRain'))
    flagged_events.append(move_fig(df, [], ['lowRunFlag'], '2_noRun'))
    flagged_events.append(move_fig(df, [], ['ratioFlag'], '3_ratiogt1'))
    exclusive_events = [e for sublist in flagged_events for e in sublist]

    # could be ok for runoff, exclusive for peak
    flagged_events.append(move_fig(df, exclusive_events,
        ['noRunRateFlag'], '4_noRunRate'))

    # non exclusive
    flagged_events.append(move_fig(df, exclusive_events,
        ['missingRunDAPFlag'], '5_missingRunDAPFlag'))
    flagged_events.append(move_fig(df, exclusive_events,
        ['rainCodeFlag', 'rainTimeFlag' ,'rainIntensityFlag'], '6_estRain'))
    flagged_events.append(move_fig(df, exclusive_events,
        ['runEventCodeFlag' ], '7_estRun'))
    flagged_events.append(move_fig(df, exclusive_events,
        ['runTooLateFlag'], '8_runTooLate'))

    flagged_events.append(move_fig(df, exclusive_events,
        ['rainLateFlag'], '9_rainLate'))
    flagged_events.append(move_fig(df, exclusive_events,
        ['runTimeFlag'], '10_runTime'))
    flagged_events.append(move_fig(df, exclusive_events,
        ['runCalc_dFlag'], '11_runCalc_d'))
    flagged_events.append(move_fig(df, exclusive_events,
        ['runTooLateFlag2'], '12_runTooLate2'))
    try:
        flagged_events.append(move_fig(df, exclusive_events,
        ['sameRainFlag'], '13_sameRain'))
    except:
        pass

    for fig in glob.glob('*.png'):
        if fig not in [item + '.png' for sublist in flagged_events for item in sublist]:
            shutil.copy(fig, f'unflagged_events/{fig}')
        os.remove(fig)


def legend_without_duplicate_labels(ax):
    handles, labels = ax.get_legend_handles_labels()
    unique = [(h, l) for i, (h, l) in
              enumerate(zip(handles, labels)) if l not in labels[:i]]
    if unique:
        ax.legend(*zip(*unique), fontsize=legendSize)
    return ax


def plot_hyeto_hydro_3panels_unest(flume, event, df_rain, df_run, runVDAP):

    xmin, xlim, hrticks = get_xlim_hrticks(df_rain, df_run)

    fig, ax = plt.subplots(figsize=(10, 8))


    ax1 = plt.subplot(3, 1, 1)
    plt.title(f'Flume {flume}, Event {event}', fontsize=titleSize,
              fontweight='bold', color=greyText)

    if len(df_rain) > 0:
        for gauge in df_rain.gauge.unique():
            df_ = df_rain.loc[df_rain.gauge==gauge, :]
            label = f'gauge {gauge}, total rainfall={df_.accDepth.max():.2f}mm'
            plt.plot(df_[df_.intensityCode_a==0].elapsedTime,
                     df_[df_.intensityCode_a==0].accDepth, '-o', markersize=msize)
            plt.plot(df_[df_.rainCode==0].elapsedTime,
                     df_[df_.rainCode==0].accDepth, '-o', markersize=msize)
        get_plt(ax1, False, '', 'Acc. Rainfall (mm)', xmin, xlim, hrticks)
        # legend_without_duplicate_labels(ax1)


    ax2 = plt.subplot(3, 1, 2)
    if len(df_rain) > 0:
        for gauge in df_rain.gauge.unique():
            df_ = df_rain.loc[df_rain.gauge==gauge, :]
            label = f'gauge {gauge}, total rainfall={df_.accDepth.max():.2f}mm'
            plt.plot(df_.elapsedTime, df_.rainRate, '-o',
                     markersize=msize,label=label)
            plt.plot(df_[df_.intensityCode_a>0].elapsedTime,
                     df_[df_.intensityCode_a>0].rainRate, '*',
                        markersize=msize+3, label='estimated rain', color='r')
            plt.plot(df_[df_.rainCode>0].elapsedTime,
                    df_[df_.rainCode>0].rainRate, '*',
                    markersize=msize+3, label='estimated rain', color='r')
        get_plt(ax2, False, '', 'Rainfall Rate (mm/hr)', xmin, xlim, hrticks)
        # legend_without_duplicate_labels(ax2)


    ax3 = plt.subplot(3, 1, 3)
    label = f'Total Runoff: {runVDAP:.2f}mm'

    if len(df_run) > 0:
        plt.plot(df_run.elapsedTime, df_run.runoffRate_DAP, '-o',
                 label=label, color='b', markersize=7)
        if sum(df_run.runCode)>0:
            plt.plot(df_run[df_run.runCode>0].elapsedTime,
                     df_run[df_run.runCode>0].runoffRate_DAP, '*',
                     markersize=msize+3, label='estimated runoff', color='r')
        get_plt(ax3, True, 'Time (min)', 'Runoff Rate (mm/hr)', xmin, xlim, hrticks)
    else:
        plt.text(0.1, 0.8,
                (f'No runoff rates. Total Runoff: '
                 f'{runVDAP:.2f}mm'), color=greyText, fontsize=labelSize)

    plt.tight_layout()
    figname = f'hyeto_hydro_graphs/{event}.png'
    plt.savefig(figname, transparent=True)
    plt.close(fig)

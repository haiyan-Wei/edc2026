import os
import logging
import datetime
import numpy as np
import pandas as pd
from glob import glob1
from query_DAP_server import *
from utils import reduce_df_size

""" query functions
        - query_rainfall
        - query_runoff
        - query_sm
        - query_sediment

    runoff function
        - aggregate_runoff_segments

    alignment functions
        - align_runoff_timeStamps
        - align_rainfall_timeStamps

    summary table functions
        - save_results
        - get_flags
        - get_summary_table

    sameRain functionss
        - get_sameRainFlag
        - smRainFlag_update
        """


def aggregate_runoff_segments(df_segment, hr):

    """ objectiveL to merge runoff segments if interval is less than assigned threshold
		input: df_segment, runoff segments queried from DAP
		output: df_event; df_segment with aggregation flags and event name
		agg_flag added to df_segment table:
		- 0: segments that were aggregated into events and should be removed after the aggregation
		- 1: no need for aggregation
		- 2: aggregate segments into 1 event (endTime remains the same and startTime changed to the startTime of the previous segment)"""

    df_segment = df_segment.reset_index(drop=True)    
    
    df_segment['event'] = df_segment['segment']
    df_event = df_segment.copy()

    df_segment = df_segment.assign(intervalHr=(
        df_segment.startTime - df_segment.endTime.shift(1))/np.timedelta64(1, 'h'))

    if df_segment.intervalHr.min() < hr:  

        df_segment = df_segment.assign(agg_flag=1)

        for i in range(len(df_segment)-1):

            if ((df_segment.loc[i+1, 'dataType']==df_segment.loc[i, 'dataType']) &
               (df_segment.loc[i+1, 'intervalHr'] < hr)):

                df_segment.loc[i+1, 'duration_DAP'] = np.sum(df_segment.loc[i, 'duration_DAP'])
                df_segment.loc[i+1, 'obsRunoff'] = (
                    np.sum(df_segment.loc[i:i+1, 'obsRunoff']))
                df_segment.loc[i+1, 'obsPeak'] = np.max(df_segment.loc[i:i+1, 'obsPeak'])
                df_segment.loc[i+1, 'startTime'] = df_segment.loc[i, 'startTime']
                df_segment.loc[i+1, 'event'] = df_segment.loc[i, 'event']
                df_segment.loc[i+1, 'agg_flag'] = 2
                df_segment.loc[i, 'agg_flag'] = 0

                # add up missingRunDAPFlag (if 0, then ignore)
                if np.sum(df_segment.loc[i:i+1, 'missingRunDAPFlag']) > 0:
                    df_segment.loc[i+1, 'missingRunDAPFlag'] = (
                    np.sum(df_segment.loc[i:i+1, 'missingRunDAPFlag']))

		# get df_event
        df_event = df_segment.loc[df_segment.agg_flag>=1, :]
        df_event = df_event.reset_index(drop=True)

		# drop intervalHr and agg_flag
        df_event = df_event.drop(columns=['intervalHr', 'agg_flag'])

    # change column name
    df_segment = df_segment.rename(columns={'obsRunoff': 'accObsRunoff'})


    return df_event, df_segment



def query_rainfall(df_event, watershed, gauges, rainHr, rainAggHr, runoffAggHr):

    """
        input:
            df_event: aggregated runoff event list with startTime and endTime

        local:
            df_rainRaw_: all available rainfall records at selected gauge

        returns:
            df_rainRaw: all available rainfall records at all gauges
            df_rain: collection of selected rainfall records for all runoff events
            df_event: updated event table with rainfall information
        """

    df_event = df_event.reset_index(drop=True)
    df_rainRaw, df_rain = pd.DataFrame(), pd.DataFrame()

    for gauge in gauges:

        # query all rainfall rates
        df_rainRaw_ = query_DAP_rain_rates(watershed, gauge)

        df_rainRaw_ = reduce_df_size(df_rainRaw_)

        logging.info(f'\n\nat gauge {gauge}:\n{len(df_rainRaw_)} '
            f'rainfall records are available from DAP. Availability: '
            f'{df_rainRaw_.timeStamp.min()} to {df_rainRaw_.timeStamp.max()}\n')

        # match rainfall with runoff events
        for i in range(len(df_event)):

            event, ad_type = df_event.event[i], df_event.dataType[i]
            runStartTime, runEndTime = df_event.startTime[i], df_event.endTime[i]

            print(f'retrieve rainfall rates at gauge {gauge} for event {event}')

            startTimeRainHr = runStartTime - pd.DateOffset(hours=rainHr)
            df_ = df_rainRaw_.loc[(df_rainRaw_.dataType==ad_type) &
                                  (df_rainRaw_.rainStartTime >= startTimeRainHr) &
                                  (df_rainRaw_.rainStartTime <= runEndTime), :]

            if len(df_) > 0:

                # calculate interval                    
                df_ = df_.assign(event=event,
                        intervalHr= df_.timeStamp.diff(1).dt.total_seconds()/3600.)
                        # interval shouldn't be negative, but it is for gauge 17	9/18/2014	04:42 - the last segment ended at 4:46

                if (len(df_.rainStartTime.unique())>1):

                    df_ = df_.reset_index(drop=True)

                    # if more than one segment and there is interval > rainAggHr, exclude rainfall before the hiatus
                    # (EDC does not break a segment with same startTime, for now, even it has long hiatus)
                    if (sum(df_.intervalHr>rainAggHr)>0):

                        for rainStart in df_.rainStartTime.unique()[1:]:

                            idx = df_[df_.rainStartTime==rainStart].index.min()

                            if (df_.intervalHr[idx] > rainAggHr) & \
                            (df_.timeStamp[idx-1] < \
                                (runStartTime-pd.DateOffset(hours=runoffAggHr))):
                                # (df_.timeStamp[idx-1] < runStartTime):
                                    df_ = df_.loc[idx:, :]

                # added 202308
                else:
                    if (df_.rainStartTime.values[0] < runStartTime-pd.DateOffset(hours=runoffAggHr)):
                        df_ = pd.DataFrame()

                df_ = df_.reset_index(drop=True)
                df_rain = pd.concat([df_rain, df_], axis=0)

        df_rain = df_rain.reset_index(drop=True)
        df_rainRaw = pd.concat([df_rainRaw, df_rainRaw_], axis=0).reset_index(drop=True)


        df_rainRaw.to_csv('df_rainRaw.csv')


    # update df_event, calculate rainStartTime and rainEndTime
    for i in range(len(df_event)):
        event = df_event.event[i]
        df_ = df_rain.loc[df_rain.event==event, :]
        df_event.loc[i, 'rainStartTime'] = df_.timeStamp.min()
        df_event.loc[i, 'rainEndTime']= df_.timeStamp.max()

    return df_rain, df_event


def query_runoff(df_event, watershed, flume):

    """
        This module
            - finds corresponding runoff for each event in table df_event

        Input:
            - df_event: for events starting and ending time
            - watershed: for query runoff records
            - flume: for query runoff records

        local:
            df_runRaw: all available runoff records from DAP

        return:
            df_runoff: runoff rates for each event
        """

    # query all runoff records at selected flume
    df_runRaw = query_DAP_runoff_rates(watershed, flume)
    df_runRaw.runCode = df_runRaw.runCode.astype('int32')
    df_runRaw = reduce_df_size(df_runRaw)

    logging.info(f'\n\nat flume{flume}:\n{len(df_runRaw)} '
        f'runoff records are available from DAP. Availability: '
        f'{df_runRaw.timeStamp.min()} to {df_runRaw.timeStamp.max()}\n')

    df_runoff = pd.DataFrame()

    for i in range(len(df_event)):

        event, ad_type = df_event.event[i], df_event.dataType[i]
        runStartTime, runEndTime = df_event.startTime[i], df_event.endTime[i]

        print(f'retrieve runoff rates for event {event} ({i+1} of {len(df_event)})')

        df_ = df_runRaw.loc[(df_runRaw.dataType==ad_type) &
                            (df_runRaw.startTime>=runStartTime) &
                            (df_runRaw.startTime<=runEndTime), :]

        if len(df_) == 0:
            logging.info(f'no runoff rates for event {event}')

        else:
            df_ = df_.assign(event=event)
            df_runoff = pd.concat([df_runoff, df_], axis=0)

    df_runoff = df_runoff.reset_index(drop=True)

    return df_runoff, df_runRaw


def query_sm(flume, df_rain, df_event):

    print(f'reading soil moisture data ...')

    df_sm_raw = pd.read_csv(
        # f'{os.path.dirname(__file__)}/Lucky_hills_input_data/sm_lucky_hills.csv',
        f'{os.path.dirname(__file__)}/inputs_wg/wg_sm_test.csv',
        parse_dates=['DateTime'])

    df_sm_raw = reduce_df_size(df_sm_raw)

    logging.info(f'\n\nSoil moisture available between '
        f'{df_sm_raw.DateTime.min()} and {df_sm_raw.DateTime.max()}')

    obsSat = []
    for event in df_event.event:

        print(f'retrieve soil moisture for event {event}')

        s = df_rain.loc[df_rain.event==event, 'rainStartTime'].min()

        # get the earlist rainStartTime for all gauges
        if s >= df_sm_raw.DateTime.min():

            closest_index = df_sm_raw.loc[df_sm_raw.DateTime <= s].index[-1]
            smTime = df_sm_raw.loc[closest_index, 'DateTime']

            if (s-smTime).total_seconds()/3600. > 24:
                obsSat.append(np.nan)
            else:
                obsSat.append(df_sm_raw.loc[closest_index, 'sat'])

        else:
            obsSat.append(np.nan)

    df_sm = pd.DataFrame().assign(event=df_event.event, obsSat=obsSat)

    return df_sm


def query_sediment(df_event, watershed, flume):

    df_sediRaw = query_DAP_sedi_mass(watershed, flume)

    totalSediKg = []
    for i in range(len(df_event)):

        print(f'retrieve sediment for event {df_event.event[i]}')
        runStartTime, runEndTime = df_event.startTime[i], df_event.endTime[i]

        df_ = df_sediRaw.loc[(df_sediRaw.RunoffEventDateTime >= runStartTime) &
                             (df_sediRaw.RunoffEventDateTime <= runEndTime), :]

        if len(df_) == 0:
            totalSediKg.append(np.nan)
        else:
            totalSediKg.append(df_.sum(numeric_only=True).SedimentYield*0.453592) # from lb to kg

    df_sedi = pd.DataFrame().assign(event=df_event.event, obsSediKg=totalSediKg)

    return df_sedi


def align_runoff_timeStamps(df_event, df_runoff):

    """ this function
        - aligns runoff elapsedTime based on firstRainStart
        - calculates runoff volume and elapsedTime
        """

    df = pd.DataFrame()

    for i, event in enumerate(df_event.event.unique()):

        print(f'align runoff time stamps for event {event} ({i+1} of {len(df_event.event.unique())})')

        df_ = df_runoff[df_runoff.event==event].reset_index(drop=True)

        if len(df_) > 1:

            firstRainStart = df_event[df_event.event==event].rainStartTime.values[0]

            if pd.isnull(firstRainStart):
                df_ = df_.assign(elapsedTime=(
                    df_.timeStamp-df_.timeStamp.min()).dt.total_seconds()/60.)  
            else:
                df_ = df_.assign(elapsedTime=(
                    df_.timeStamp-firstRainStart).dt.total_seconds()/60.)

            df_ = df_.assign(intervalHr=(
                df_.timeStamp.diff(1).dt.total_seconds()/3600.))
            df_.loc[0, 'intervalHr'] = 0
            df_ = df_.assign(accDepth=(df_.runoffRate_DAP*df_.intervalHr).cumsum())

            df =  pd.concat([df, df_], axis=0)
            

    newColOrder = ['flume', 'event', 'dataType', 'startTime', 'timeStamp',
                   'elapsedTime_DAP', 'runoffRate_DAP', 'runoffDepth_DAP',
                   'accDepth', 'runCode', 'elapsedTime', 'intervalHr']

    df = df[newColOrder].reset_index(drop=True)

    return df


def align_rainfall_timeStamps(df0):

    """ calculates elapsedTime based on the first rainStartTime
        calculates rainRate based on accDepth_DAP
            - treats accDepth_DAP as the original measurements
                from rain gauges (not rate)
            - calculates rainRate and they might be different
                from the rate from DAP database
        """

    df = pd.DataFrame()

    for event in df0.event.unique():

        print(f'align rainfall time stamps for event {event}')

        df_pre = pd.DataFrame()

        for gauge in df0.gauge.unique():

            df_ = df0[(df0.event==event) & (df0.gauge==gauge)]

            if len(df_.rainStartTime.unique()) > 1:

                df_ = df_.sort_values(by=['rainStartTime', 'timeStamp'])

                startTimes = df_.rainStartTime.unique()
                accDepths = [
                    df_[df_.rainStartTime==s].accDepth_DAP.max() for s in startTimes]
                accDepths = np.cumsum(accDepths[:-1])
                df_ = df_.assign(accDepth=df_.accDepth_DAP)
                for s, acd in zip(startTimes[1:], accDepths):
                    df_.loc[(df_.gauge==gauge) & (df_.rainStartTime==s), 'accDepth'] = (
                        df_.loc[(df_.gauge==gauge) & (df_.rainStartTime==s),
                        'accDepth_DAP'] + acd)

            else:
                df_ = df_.assign(accDepth=df_.accDepth_DAP)
            df_ = df_.assign(rainRate=df_.accDepth.diff(1)/df_.intervalHr)
            df_pre =  pd.concat([df_pre, df_], axis=0)


        firstRainStart = df_pre.rainStartTime.min()
        df_pre = df_pre.assign(elapsedTime=(
            df_pre.timeStamp-firstRainStart).dt.total_seconds()/60.)
        

        df =  pd.concat([df, df_pre], axis=0)


    newColOrder = ['event', 'dataType', 'gauge', 'rainStartTime','timeStamp',
                   'elapsedTime', 'intervalHr', 'accDepth_DAP', 'accDepth',
                   'rainRate', 'rainCode', 'intensityCode_a', 'timeCode_a']

    df = df[newColOrder].reset_index(drop=True)

    return df


def get_sameRainFlag(df):

    df = df.assign(sameRainFlag=0,sameRainEvent=0,
                   rainSprerainEHr=[(startTime-endTime).total_seconds()/3600. 
                for startTime, endTime in zip(df.startTime, df.endTime.shift(1))])

    for i in range(1, len(df)):
        if (df.loc[i, 'rainSprerainEHr'] < 0) and \
           (df.loc[i, 'dataType']==df.loc[i-1, 'dataType']):
           df.loc[i-1:i, 'sameRainFlag'] = 1

    # add eventID (sameRainEvent) to df
    # This is done to differenciate independent events
    df0 = df[df.sameRainFlag==1]
    n = 1
    for i in df0.index:
        # added condition np.isnan(df0.loc[i, 'rainSprerainEHr']) on 20220606,
        # an error detected for 103: event "d20180616-100045" was assigned to
        # the same "sameRainEvent" with event "d20160912-145645",
        # because event before "d20180616-100045" does not have
        # rainStartTime and rainEndTime. As a results, its rainSprerainEHr
        # is NaN. Now the condition is either greater than 0 or isnan
        if (df0.loc[i, 'rainSprerainEHr'] > 0) | \
           (np.isnan(df0.loc[i, 'rainSprerainEHr'])) & \
           (df0.loc[i, 'sameRainFlag'] >= 0):
            df.loc[i:, 'sameRainEvent'] = n
            n+= 1
    df.loc[df.sameRainFlag.isnull(), 'sameRainEvent']=float('NaN')

    return df


def smRainFlag_update(df, df_runoff, df_rain, df_sm, df_sedi):

    """ update rainfall rate, runoff rate, sediment,
        and event table based on smRainFlag """

    # get sameRainFlag  
    df = get_sameRainFlag(df)

    if df.sameRainEvent.sum() == 0:
        return df, df_runoff, df_rain, df_sedi
    else:
        df_rain_agg = pd.DataFrame()
        for e in np.arange(1, df.sameRainEvent.max()+1):
            events = df[df.sameRainEvent==e].event.tolist()
            df_ = df_rain.loc[df_rain.event.isin(events)]

            for gauge in df_.gauge.unique():

                print(f'aggregate rainfall at gauge {gauge} for event {events}')

                df_g = df_[df_.gauge==gauge]
                df_g = df_g.assign(event=events[0])
                df_g = df_g.sort_values(by=['timeStamp'])

                startTimes = df_g.rainStartTime.unique()
                accDepths = [
                    df_g[df_g.rainStartTime==s].accDepth_DAP.max() for s in startTimes]
                accDepths = np.cumsum(accDepths[:-1])
                df_ = df_.assign(accDepth=df_.accDepth_DAP)
                for s, acd in zip(startTimes[1:], accDepths):
                    df_g.loc[(df_g.gauge==gauge) & (df_g.rainStartTime==s), 'accDepth'] = (
                        df_g.loc[(df_g.gauge==gauge) & (df_g.rainStartTime==s), 'accDepth_DAP'] + acd)

                df_g = df_g.assign(elapsedTime=(
                    df_g.timeStamp-df_.timeStamp.min()).dt.total_seconds()/60.)

                df_rain_agg =  pd.concat([df_rain_agg, df_g], axis=0)


        df_rain = df_rain[
            df_rain.event.isin(df.event[df.sameRainFlag!=1])].append(df_rain_agg)
        df_rain = df_rain.sort_values(by=['dataType', 'event', 'gauge','timeStamp'])


        # update runoff rates
        df_run_agg = pd.DataFrame()
        for e in np.arange(1, df.sameRainEvent.max()+1):
            events = df[df.sameRainEvent==e].event.tolist()
            print(f'aggregate runoff for event {events}')
            df_ = df_runoff.loc[df_runoff.event.isin(events)]
            firstRainStart = df_rain_agg.loc[
                df_rain_agg.event==events[0], 'timeStamp'].min()
            df_ = df_.assign(event=events[0])
            df_ = df_.assign(elapsedTime=(
                df_.timeStamp-firstRainStart).dt.total_seconds()/60.)
            df_ = df_.assign(intervalHr=(
                df_.timeStamp.diff(1).dt.total_seconds()/3600.))
            df_ = df_.assign(accDepth=(df_.runoffRate_DAP*df_.intervalHr).cumsum())
            df_run_agg = pd.concat([df_run_agg, df_], axis=0)

        df_runoff = df_runoff[
            df_runoff.event.isin(df.event[df.sameRainFlag!=1])].append(df_run_agg)
        df_runoff = df_runoff.sort_values(by=['dataType', 'event', 'timeStamp'])

        # no need to change soil moisture

        # update sediment
        for e in np.arange(1, df.sameRainEvent.max()+1):
            events = df[df.sameRainEvent==e].event.tolist()
            print(f'aggregate sediment for event {events}')
            df_sedi.loc[df_sedi.event==events[0], 'obsSediKg'] = (
                df_sedi[df_sedi.event.isin(events)].obsSediKg.sum())

        # update event table
        # update runoff peak and volume, keep the first one and delete the rest
        # only these two variables directly from DAP are updated here
        # other variables (such as endTime, calculated runoff volume)
        # will be updated in function get_summary_table
        for e in np.arange(1, df.sameRainEvent.max()+1):
            events = df[df.sameRainEvent==e].event.tolist()
            df.loc[df.event==events[0], 'obsRunoff'] = (
                df[df.event.isin(events)].obsRunoff.sum())
            df.loc[df.event==events[0], 'obsPeak'] = (
                df[df.event.isin(events)].obsPeak.max())

        # remove events other than the first one in event group
        event_to_delete = []
        for e in np.arange(1, df.sameRainEvent.max()+1):
            events = df[df.sameRainEvent==e].event.tolist()
            event_to_delete.append(events[1:])
        event_to_delete = [item for sublist in event_to_delete for item in sublist]
        df_updated = df[df.event.isin(event_to_delete)==False].reset_index(drop=True)

        # log events
        logging.info(f'\n\n Events with sameRainFlag aggregated:')
        for e in np.arange(1, df.sameRainEvent.max()+1):
            events = df[df.sameRainEvent==e].event.tolist()
            logging.info(events)

        logging.info(f'\n\n {len(event_to_delete)} Events with sameRainFlag removed:')
        for e in event_to_delete:
            logging.info(e)

        return df_updated, df_runoff, df_rain, df_sedi


def get_summary_table(df_event, df_rain, df_runoff, df_sm, df_sedi):


    df_event = df_event.assign(runTimeFlag=np.nan, runRainRatio=np.nan,
                               noRainFlag=np.nan, noRunRateFlag=np.nan)

    for i in range(len(df_event)):

        event = df_event.event[i]
        print(f'get summary for event {event}')

        # rainfall
        df_ = df_rain.loc[df_rain.event==event, :]
        if len(df_) == 0:
            df_event.loc[i, 'noRainFlag'] = 1
        else:
            df_event.loc[i, 'rainStartTime'] = df_.timeStamp.min()
            df_event.loc[i, 'rainEndTime'] = df_.timeStamp.max()
            df_event.loc[i, 'maxRain'] = df_.accDepth.max()
            df_event.loc[i, 'minRain'] = df_.groupby('gauge').max().accDepth.min()
            df_event.loc[i, 'obsAvgRain'] = df_.groupby('gauge').max().accDepth.mean()
            df_event.loc[i, 'nGauges'] = len(df_.gauge.unique())
            df_event.loc[i, 'rainCode'] = df_.rainCode.sum()
            df_event.loc[i, 'intensityCode_a'] = df_.intensityCode_a.sum()
            df_event.loc[i, 'timeCode_a'] = df_.timeCode_a.sum()
            df_event.loc[i, 'rainDurMin'] = df_.elapsedTime.max()

        # runoff (also get time_to_peak, obsTp, based on adjusted elapsedTime)
        df_ = df_runoff.loc[df_runoff.event==event, :]
        if len(df_) == 0:
            df_event.loc[i, 'noRunRateFlag'] = 1
        else:
            df_event.loc[i, 'runoffDur_cal'] = (
                df_.elapsedTime.max() - df_.elapsedTime.min())  #what is this?keep?
            df_event.loc[i, 'startTime'] = df_.timeStamp.min()
            df_event.loc[i, 'endTime'] = df_.timeStamp.max()
            if min(np.diff(df_.elapsedTime)) < 0:
                df_event.loc[i, 'runTimeFlag'] = 1  # runoff elapsedTime wrong
            try:
                # notice obsTp could be negative, if rain start later than runoff.
                # double check obsTp with rainLateFlag
                # (rainLate happens to positive obsTp too)
                obsTp = df_.loc[df_.runoffRate_DAP==df_.runoffRate_DAP.max(),
                            'elapsedTime'].values[0]
                df_event.loc[i, 'obsTp'] = obsTp
            except:
                # this happens to digital rates that sometimes df_ is not empty
                # but runoff rates are all NaN and obsTp calculation raises error
                df_event.loc[i, 'obsTp'] = np.nan
            # added the following to compare summary data and breakpoint data
            df_event.loc[i, 'obsPeak_calc'] = df_.runoffRate_DAP.max()
            df_event.loc[i, 'obsRunoff_calc'] = df_.accDepth.max()


        # get obsSat and obsSediKg
        df_event.loc[i, 'obsSat'] = df_sm.loc[df_sm.event==event, 'sat'].values[0]
        df_event.loc[i, 'obsSediKg'] = (
            df_sedi.loc[df_sedi.event==event, 'obsSediKg'].values[0])

    if len(df_rain.gauge.unique())==1:
        df_event=df_event.assign(
            runRainRatio=df_event.obsRunoff/df_event.obsAvgRain)

    return df_event


def get_flags(df, runTooLateHr, rainTooLow, runoffTooLow):

    print(f'Calculate flags for qualiy control')

    # calculate indicators for flags and flags
    # rainDurMin: rainfall duration
    # eventDurMin: event duration (max duration of rainfall and runoff),
    #              an option of duration for running rhem

    df = df.assign(
        rainErunSLagHr=(df.rainEndTime- df.startTime).dt.total_seconds()/3600.,
        rainSrunSLagHr=(df.rainStartTime-df.startTime).dt.total_seconds()/3600.,
        rainDurMin=(df.rainEndTime-df.rainStartTime).dt.total_seconds()/60,
        rainSprerainEHr=(
            (df.rainStartTime-df.rainEndTime.shift(1)).dt.total_seconds()/3600.),
        eventDurMin=[(max(run_end, rain_end)-rain_start).total_seconds()/60.
                     for run_end, rain_end, rain_start in
                     zip(df.endTime, df.rainEndTime, df.rainStartTime)])

    # for debug 103, a runoff event started two years ahead? tbd
    # for event, run_end, rain_end, rain_start in zip(
    #     df.event, df.endTime, df.rainEndTime, df.rainStartTime):
    #     d = (max(run_end, rain_end)-rain_start).total_seconds()/60.
    #     print(event, run_end, rain_end, max(run_end, rain_end), rain_start, d)

    df.loc[df.maxRain < rainTooLow, 'lowRainFlag'] = 1
    df.loc[df.obsRunoff < runoffTooLow, 'lowRunFlag'] = 1
    df.loc[df.obsRunoff.isnull(), 'lowRunFlag'] = 1  # added to include nan


    try:
        # not available when multiple gauges
        df.loc[df.runRainRatio > 0.99, 'ratioFlag'] = 1
    except:
        df.loc[:, 'ratioFlag'] = np.nan

    df.loc[(df.dataType=='a') & (df.runEventCode > 0), 'runEventCodeFlag'] = 1
    df.loc[(df.dataType=='d') & (df.runEventCode != 1), 'runEventCodeFlag'] = 1
    if 'runCalc_d' in df.columns:
        df.loc[df.runCalc_d == 0, 'runCalc_dFlag'] = 1
    else:
        df['runCalc_dFlag'] = np.nan

    df.loc[df.rainCode > 0, 'rainCodeFlag'] = 1
    df.loc[df.timeCode_a > 0, 'rainTimeFlag'] = 1
    df.loc[df.intensityCode_a > 0, 'rainIntensityFlag'] = 1


    for i in range(1, len(df)):
        if (df.loc[i, 'rainSprerainEHr'] < 0) and \
            (df.loc[i, 'dataType']==df.loc[i-1, 'dataType']):
            df.loc[i-1:i, 'sameRainFlag'] = 1

    df.loc[df.rainErunSLagHr <= -runTooLateHr, 'runTooLateFlag'] = 1
    df.loc[df.rainSrunSLagHr <= -runTooLateHr, 'runTooLateFlag2'] = 1  # ??
    df.loc[df.rainSrunSLagHr > 0, 'rainLateFlag'] = 1

    # the new order is to help QC, similar order as in function group_hydrographs
    newColOrder = [
        'flume', 'event', 'dataType', 'startTime', 'endTime', # event name/time
        'runoffDur_cal', 'rainDurMin', 'eventDurMin',  # duration
        'obsRunoff', 'obsRunoff_calc', 'obsPeak', 'obsPeak_calc', 'obsTp', 'obsSediKg', # observed for calibration
        'nGauges', 'maxRain', 'minRain', 'obsAvgRain', 'obsSat', # rainfall and sm
        'rainStartTime', 'rainEndTime', # rainfall time
        'runRainRatio',
        # 16 flags + runEventCode (runEventCode is included for QC, it's not a flag)
        'noRainFlag', 'lowRainFlag', 'lowRunFlag', 'ratioFlag', 'noRunRateFlag',  # exclusive flags
        'missingRunDAPFlag',   # not exclusive
        'rainIntensityFlag', 'rainTimeFlag', 'rainCodeFlag', # not exclusive, most analog
        'runEventCodeFlag', 'runEventCode',
        'runTooLateFlag', 'rainLateFlag',  'runTooLateFlag2',
        'runTimeFlag', 'runCalc_dFlag']
    
    # in come cases there is no sameRainFlag    
    if 'sameRainFlag' in list(df): 
        newColOrder = newColOrder + ['sameRainFlag']

    df = df[newColOrder].copy()

    return df


def save_results(df_runSegments, df_runEventsAgg, df_event, df_rain,
                 df_runoff, df_runRaw, df_events_flag, df_sm, wspace):

    print('Save results')

    df_runSegments.endTime = df_runSegments.endTime.dt.strftime('%Y-%m%d-%H%M%S') 
    df_runSegments.startTime = df_runSegments.startTime.dt.strftime('%Y-%m%d-%H%M%S')
    df_runSegments.to_csv('df_runSegments.csv', index=False)
    df_runEventsAgg.to_csv('df_runEventsAgg.csv', index=False)
    df_rain.to_csv('df_rain.csv', index=False)
    df_runoff.to_csv('df_runoff.csv', index=False)
    df_events_flag.to_excel('df_event_w_flag.xlsx', index=False)
    df_sm.to_csv('df_sm.csv', index=False)

    # csv2excel(wspace, f'DEC_DAP_Results.xlsx')  # this takes time

    msg = ('\n\n===== Event Summary =====\n\n'
        f'Number of runoff segments at this flume: {len(df_runSegments)}\n'
        f'Number of events after aggregation: {len(df_event)}\n'
        f'Number of events with rainfall: {len(df_rain.event.unique())}\n'
        f'Number of events with missing DAP runoff: '
        f'{sum((df_events_flag.missingRunDAPFlag>=1)==False)}\n'
        f'Number of Runoff Events with missing rainfall: '
        f'{sum(df_events_flag.noRainFlag==1)}\n\n'
        f'{len(df_runoff)}/{len(df_runRaw)} runoff records were matched with rainfall\n\n')

    logging.info(msg)

    # summarize rainfall
    df_rain_summary = df_rain.groupby('event').agg(
                        number_of_gauges=('gauge', 'nunique'),
                        max_elapsedTime=('elapsedTime', 'max'),
                        min_accDepth=('accDepth', 'min'),
                        mean_accDepth=('accDepth', 'mean'),
                        max_accDepth=('accDepth', 'max'),
                        max_rainRate=('rainRate', 'max'))
    # Finding the gauge with the max rainRate for each event
    idx = df_rain.groupby('event')['rainRate'].idxmax()
    df_rain_summary['gauge_max_rainRate'] = df_rain.loc[idx, 'gauge'].values
    df_rain_summary.to_excel('df_rain_summary.xlsx', index=True)

""" This file contains two main functions """
import os, sys
import logging
import datetime
import pandas as pd
from pathlib import Path
from query_DAP_server import query_DAP_runoff_segments
from query import (aggregate_runoff_segments, get_summary_table, get_flags, save_results, 
                         query_rainfall, align_rainfall_timeStamps, query_runoff, align_runoff_timeStamps,
                         query_sediment, smRainFlag_update)
from modeling import write_pre_smsensors
from plot_summary_table import plot_event_summary
from plot_hydro_hyeto import group_hydrographs, plot_hyeto_hydro
from utils import create_dirs, create_enter_wspace, create_loginfo_file, log_variables  


pd.options.display.float_format = '{:.2f}'.format
pd.options.display.max_rows = 99
pd.set_option('display.width', 10000)

t0 = datetime.datetime.now()


def edc_dap(watershed, flume, gauges, out, runoffAggHr, rainAggHr, rainHr,
            runoffTooLow, rainTooLow, runTooLateHr, digital_only, start_date, end_date):

    goals=(
        '1. Query runoff, rainfall, soil moisture, and sediment data from the DAP data server\n'
        '2. Create .pre files\n'
        '3. Plot hyetograph and hydrographs\n'
        '4. Create a summary table for all events\n\n'

        'Definitions:\n'
        '1. record: a measured rainfall (or runoff) value with a timestamp\n'
        '2. segment: a set of rainfall (or runoff) records between two zero records\n'
        '3. runoff-rainfall event: a series of rainfall and runoff records '
            '(or segments) that are appropriately aligned so that the selected '
            'runoff records form an independent runoff event is (are) '
            'responsive to the selected rainfall records\n\n')

    # set up wspace and create subfolders
    if gauges == 'all':
        gaugeStr = 'all_gauges'
        gauge_loc = os.path.join(os.path.dirname(__file__), 'data', 'wg', 'wg_all_gauges_loc.xlsx')
        gauges = pd.read_excel(gauge_loc).Gage.values
    elif len(gauges) > 5:
        gaugeStr = f'{len(gauges)}gauges'
    else:
        gaugeStr = 'gauge' + '_'.join(map(str, gauges))
    out = (f'{out}_{flume}_{gaugeStr}_rain{rainHr}_rainAgg{rainAggHr}_runAgg{runoffAggHr}')
	
    
    project_root = Path(__file__).resolve().parents[1]
    wspace = f'{project_root}/outputs/{out}'
    create_enter_wspace(wspace)
    create_loginfo_file('_.log', goals, t0)
    log_variables('INPUTS:', [wspace, watershed, flume, gauges, runoffTooLow, rainTooLow,
                             runoffAggHr, rainAggHr, rainHr, runTooLateHr, digital_only, start_date, end_date])    
    create_dirs(['hyeto_hydro_graphs', 'prefiles'])
  
    # STEP 1
    print(f'Processing flume {flume} with {len(gauges)} gauge(s) ...')   
    logging.info(f'===== Query runoff segments from DAP =====\n\n')

    # get runoff segments - use digital only for now
    df_runSegment = query_DAP_runoff_segments(watershed, flume)

    # all segments with missing obsRunoff with a flag of 1
    df_runSegment.loc[df_runSegment.obsRunoff.isnull(), 'missingRunDAPFlag'] = 1

    if digital_only:
        df_runSegment = df_runSegment[(df_runSegment.dataType=='d') & 
                (df_runSegment.startTime>=pd.to_datetime('2000-01-01'))]

    if start_date and end_date:
        df_runSegment = df_runSegment[(df_runSegment.startTime>=pd.to_datetime(start_date)) &
                                (df_runSegment.startTime<=pd.to_datetime(end_date))]
        
    # check the input files used in this function before running this function 
    # df_runSegment = runoff_qc_with_dap(flume, df_runSegment, digital_only)

    # get runoff events
    df_runEvent, df_runSegment = aggregate_runoff_segments(df_runSegment, runoffAggHr)

    msg = (
        f'Runoff segment table summary\n {df_runSegment.count()}\n\n'
        f'Total number of runoff segments: {len(df_runSegment)}\n'
        f'  - number of analog segments: {sum(df_runSegment.dataType=="a")}\n'
        f'  - number of digital segments: {sum(df_runSegment.dataType=="d")}\n'
        f'  - {sum(df_runSegment.accObsRunoff.isnull())} segments'
        f' with missing runoff (blank)\n'
        f'  - {sum(df_runSegment.accObsRunoff==0)} runoff segments with 0 runoff\n\n'
        f'Total Number of Runoff Events with "runoffAggHr" applied:'
        f' {len(df_runEvent)}\n'
        f'  - "runoffAggHr" was applied to all runoff segments'
        f' (including missing and 0)\n'
        f'  - {len(df_runSegment) - len(df_runEvent)} segments were aggregated\n')
    logging.info(msg)

    # STEP 2
    logging.info('\n\n===== Query rainfall, runoff, soil moisture =====')

    df_event, df_runoff, df_rain, df_sat, df_sedi, df_runRaw = (
        query_rain_run_sm_sedi(df_runEvent, watershed, flume,
        gauges, rainHr, rainAggHr, runoffAggHr))

    df_event = get_summary_table(df_event, df_rain, df_runoff, df_sat, df_sedi)

    df_event_flag = get_flags(df_event, runTooLateHr, rainTooLow, runoffTooLow)


    # STEP 3 
    save_results(df_runSegment, df_runEvent, df_event, df_rain, df_runoff,
                 df_runRaw, df_event_flag, df_sat, wspace)


    if False: # to save time by reading previously saved tables
        df_event_flag = pd.read_excel('df_event_w_flag.xlsx', sheet_name='data')
        df_rain = pd.read_csv('df_rain.csv')
        df_runoff = pd.read_csv('df_runoff.csv')
        df_sat = pd.read_csv('df_sat.csv')


    # write_pre('prefiles', df_event_flag, df_rain, df_sat, watershed)
    write_pre_smsensors('prefiles', df_event_flag, df_rain, df_sat, watershed)
    plot_event_summary(df_event_flag)
    plot_hyeto_hydro(flume, df_event_flag, df_rain, df_runoff)

    group_hydrographs(df_event_flag)

    print(os.getcwd())
    logging.info(f'\n\n===== THE END =====\nTime to complete: '
                 f'{datetime.datetime.now()-t0}')


def query_rain_run_sm_sedi(df_event, watershed, flume, gauges, rainHr,
                           rainAggHr, runoffAggHr):

    """ This module loops through all runoff events and:
        1. query runoff rates
        2. query rainfall based on gauge id and rainHr and rainAggHr
        3. query sediment based on runoff start time and end time
        4. query soil moisture

        df_rainRaw: all rainfall records available at selected gauges
                    when multiple gauges, df_rainRaw gets big, be aware.
        df_rain: rainfall records matched to runoff events
        df_runoff: runoff records matched to runoff events
        df_sat: soil moisture matched to runoff events (and gauges)
        df_sedi: total sediment in kg for each runoff event
        """

    df_rain, df_event = query_rainfall(df_event, watershed, gauges, rainHr,
                                       rainAggHr, runoffAggHr)
    
    df_rain = rain_qc_with_dap(flume, df_rain) # remove some segments

    df_rain = align_rainfall_timeStamps(df_rain)  # calculate rainRate

    df_runoff, df_runRaw = query_runoff(df_event, watershed, flume)

    df_runoff = align_runoff_timeStamps(df_event, df_runoff)

    # df_sat = query_sm(flume, df_rain, df_event) # for LH
    df_sat = get_sat_from_sm(df_event, df_rain) # for larger watersheds in WG

    df_sedi = query_sediment(df_event, watershed, flume)

    df_event, df_runoff, df_rain, df_sedi = smRainFlag_update(df_event,
            df_runoff, df_rain, df_sat, df_sedi)
    
    return df_event, df_runoff, df_rain, df_sat, df_sedi, df_runRaw


def runoff_qc_with_dap(flume, df_runSegment, digital_only):

    """ remove those segments that do not showup in downloaded data from DAP, by comparing runoff starttime
    reasons and examples for flume 1:
    A very long runoff segment that lasted about a week - event d20210814-152400
    and a runoff segment starts with Elapsed Time = 510min. (should be 0)
    '2021-08-15 19:42:00', '2021-08-15 08:19:00',
    
    This is a runoff segment does not show up on DAP web - for event d20110909-1556
    '2011-09-09 23:34:00', '2011-09-10 06:41:00', '2011-09-10 08:26:31',
    
    This is a runoff segment does not show up on DAP web - for event d20000809
    '2000-08-10 00:26:00', '2000-08-10 08:02:00'

    this function also removes runoffvolume=0 that do not showup in donwloaded file

    there's a functon to manually remove rainfall segments. 
    It is not done automatically like runoff here. """

    dap_download_dir = Path(__file__).resolve().parents[1] / 'inputs' / 'runoff_rates'
    if digital_only:
        if flume <= 5:
            dap_runoff_d_file = dap_download_dir / 'flume1-5_runoff_rates_2000-2022_digital.xlsx'
            df_dap_runoff_segment = pd.read_excel(dap_runoff_d_file, skiprows=27, header=None)    
        elif flume <= 10:        
            dap_runoff_d_file = dap_download_dir / 'flume6-10_runoff_rates_2000-2022_digital.xlsx'
            df_dap_runoff_segment = pd.read_excel(dap_runoff_d_file, skiprows=24, header=None)
        else:
            dap_runoff_d_file = dap_download_dir / 'flume11-126_runoff_rates_2000-2022_digital.xlsx'
            df_dap_runoff_segment = pd.read_excel(dap_runoff_d_file, skiprows=51, header=None)
        
    else:
        if flume <= 10:
            dap_runoff_a_file = dap_download_dir / 'flume1-10_runoff_rates_1953-1999_analog.xlsx'
            df_dap_runoff_segment = pd.read_excel(dap_runoff_a_file, skiprows=37, header=None)        
        else:
            dap_runoff_a_file = dap_download_dir / 'flume11-126_runoff_rates_1953-1999_analog.xlsx'       
            df_dap_runoff_segment = pd.read_excel(dap_runoff_a_file, skiprows=51, header=None)

    df_dap_runoff_segment.columns = ['flume', 'date', 'start_time', 'elapsed_time', 'runoff_rate', 'runoff_volume', 'code']
    df_dap_runoff_segment = df_dap_runoff_segment[df_dap_runoff_segment.flume==flume]
    df_dap_runoff_segment['start_time'] = pd.to_datetime(df_dap_runoff_segment['date'] + ' ' + df_dap_runoff_segment['start_time'].astype(str))

    # because dap output does not report second in start time, force seconds to be 0 for all segments
    # this shouldn't change the number of segments because no 2 events happened in the same minute - verified for flume 1
    # just in case:
    n = len(df_runSegment.startTime.unique())
    df_runSegment.startTime=df_runSegment.startTime.astype('datetime64[m]') 
    
    if len(df_runSegment.startTime.unique()) != n:
        print('check runoff')
        sys.exit()
    
    # df_runSegment = df_runSegment[df_runSegment.startTime.isin(df_dap_runoff_segment.start_time)]
    
    if flume == 1:    
        segment_to_be_removed = ['2021-08-15 08:19:00'] # this is a runoff segment that starts with Elapsed Time of 510min. (should be 0)
        for s in segment_to_be_removed:
            segment_to_be_removed = pd.to_datetime(s)
            df_runSegment = df_runSegment[df_runSegment.startTime!=segment_to_be_removed].reset_index(drop=True)               

    return df_runSegment


def rain_qc_with_dap(flume, df_rain):

    # only the 85 digital gauges are screened, and only for runoff-generating rainfall segments
    # This will change .pre files and the graphs
    project_root = Path(__file__).resolve().parents[1]
    df_rain_to_rm = pd.read_excel(project_root / 'inputs' /'rainfall_to_be_removed_for_flume.xlsx', sheet_name='qc_rain_to_rm')
    df_rain_to_rm = df_rain_to_rm[df_rain_to_rm.dap_flag=='inconsistent with dap']
    df_rain_to_rm = df_rain_to_rm.drop_duplicates(subset=['gauge', 'rainStartTime'])
    if len(df_rain) >0:
        if len(df_rain_to_rm) > 0:
            for index, row in df_rain_to_rm.iterrows():
                df_rain = df_rain[~((df_rain.gauge==row.gauge) & (df_rain.rainStartTime==row.rainStartTime))]
    return df_rain
    

def get_sat_from_sm(df_event, df_rain):

    # search sm before rainfall starttime for each gauge, from previousely compiled table, 
    # convert them into sat and create a df

    print('get Sat by event and by gauge')

    default_sat = 0.20

    def convert_to_datetime(row):
        julian_day = row['day']
        year = row['year']
        hour = row['hour']
        minute = row['minute']
        
        base_date = datetime.datetime(year, 1, 1)
        date = base_date + datetime.timedelta(days=julian_day - 1, hours=hour, minutes=minute)
        return date
    
    def calculate_sat(sm5_before_startTime, bulk_density):
        porosity = (1 - bulk_density / 2.65) * 100
        sat = sm5_before_startTime / porosity
        return sat

    sm_data_root = Path(__file__).resolve().parents[1] / 'inputs'/ 'soil_moisture'
    sm_data_dir = sm_data_root / 'smdata_allyears'
    bulk_density = sm_data_root / 'WGEW_soil_moisture_sensors.xlsx'
    df_sm_sensor = pd.read_csv(sm_data_root / 'closest_1_sm_for_wg_gauges.csv')
    df_bulk_density = pd.read_excel(bulk_density, sheet_name='loc_rg')

    df_sat = pd.DataFrame(columns=['event', 'gauge', 'sat'])

    for gauge in df_rain.gauge.unique():

        sm_sensor = df_sm_sensor.loc[df_sm_sensor.gauge==gauge, 'Site'].values[0]
        porosity = df_bulk_density.loc[df_bulk_density.Site==sm_sensor, 'BKD_5cm'].values[0]
        df_sensor = pd.read_csv(sm_data_dir / f'wg_sm_data_{sm_sensor}.csv')
        df_sensor.year =df_sensor.year.astype('int64')
        df_sensor.day =df_sensor.day.astype('int64')
        df_sensor.hour =df_sensor.hour.astype('int64')
        df_sensor.minute =df_sensor.minute.astype('int64')
        df_sensor['timestamp'] = df_sensor.apply(convert_to_datetime, axis=1)

        for event in df_event.event.unique():
            
            df_rain_gauge_ = df_rain[(df_rain.event==event) & (df_rain.gauge==gauge)]
            
            if len(df_rain_gauge_) > 0:

                rainStartTime = df_rain_gauge_.rainStartTime.min()  
                
                if rainStartTime > df_sensor.timestamp.min():                       
                    smts_before_startTime = df_sensor[df_sensor['timestamp'] <= rainStartTime].iloc[-1].timestamp
                    sm5_before_startTime = df_sensor[df_sensor['timestamp'] <= rainStartTime].iloc[-1].sm5                        
                    if (rainStartTime - smts_before_startTime) > datetime.timedelta(hours=12):
                        sat = default_sat
                    else:
                        sat = calculate_sat(sm5_before_startTime, porosity)
                        if (sat > 0.99) or (sat < default_sat):
                            sat = default_sat
                else:
                    sat = default_sat         
                    # print(gauge, event, sm_sensor, 'no data')           
            else:
                sat = default_sat

            df_sat.loc[len(df_sat), :] = [event, gauge, sat]

    return df_sat


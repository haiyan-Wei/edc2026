import os
import math
import pandas as pd
import logging
from pathlib import Path




def write_pre_smsensors(pre_folder, df, df_rain, df_sat, watershed):

    """ Use soil moisture from soil moisture sensors close to the rain gauge"""

    logging.info('\n\n===== Write .pre files =====')
    input_data_dir = Path(__file__).resolve().parents[1] / 'inputs' 
    df_xy = pd.read_excel(input_data_dir / 'wg_all_gauges_loc.xlsx')    


    for event in df.event:

        print(f'create .pre file for event {event}')

        df_ = df_rain.loc[df_rain.event==event, :]

        if len(df_) > 0:

            preOut = f'{event}.pre'
            f = open(f'{pre_folder}/{preOut}', 'w')
            f.write(f'! {len(df_rain.gauge.unique())} gauge(s)\n')
            f.write(f'! {len(df_.gauge.unique())} gauge(s) with rainfall greater than 0\n')
            f.write(f'! Rainfall Start at: {df_.timeStamp.min()}\n\n')

            for gauge in df_rain.gauge.unique():  # use all gauges in df_rain

                X = df_xy.loc[
                    (df_xy.Gage==gauge) & (df_xy.Watershed==watershed), 'East'].values[0]
                Y = df_xy.loc[
                    (df_xy.Gage==gauge) & (df_xy.Watershed==watershed), 'North'].values[0]

                # print(event, gauge)
                SAT = df_sat[(df_sat.event==event) & (df_sat.gauge==gauge)].sat.values[0]

                df_g = df_.loc[df_.gauge==gauge, ['elapsedTime', 'accDepth']]

                if len(df_g) == 0:
                    df_g = pd.DataFrame(data=[[0, 0],[df_.elapsedTime.max().total_seconds()/60, 0]],
                                        columns=['elapsedTime', 'accDepth'])
                else:
                    # Convert elapsedTime to minutes if it's a timedelta
                    if pd.api.types.is_timedelta64_dtype(df_g.elapsedTime):
                        df_g['elapsedTime'] = df_g.elapsedTime.dt.total_seconds()/60                    

                # ----- added on 202208(LH): some gauges contains duplicated rainfall rates
                if sum(df_g.duplicated()) > 0:
                    df_g = df_g.drop_duplicates()
                    logging.info(f'duplicated rainfall timestamps/rates removed for {event}')

                # ----- added on 202209(WG): if decreasing depth, skip the gauge
                if (df_g.accDepth.shift(1)-df_g.accDepth).max()>0:
                    logging.info(f'decreasing depth value {event} at gauge {gauge}')
                elif (df_g.elapsedTime.shift(1)-df_g.elapsedTime).max()>=0:
                    logging.info(f'time not increasing {event} at gauge {gauge}')
                else:
                    if df_g.elapsedTime.min() != 0.0:
                        df_g.loc[len(df_g), :]= [0,0]
                        df_g.sort_values(by=['elapsedTime'], inplace=True)

                    # ----- write file header, location, sat, n, and variable names
                    f.write(f'! GAUGE #{gauge}\n')
                    f.write(f'\nBEGIN GAUGE  {gauge}\n')
                    f.write(f'X =     {X}\n')
                    f.write(f'Y =     {Y}\n')
                    f.write(f'SAT =   {SAT:.4f}\n')
                    f.write(f'N =     {len(df_g)}\n\n')
                    f.write('TIME     DEPTH ! (mm)\n')

                    # ----- write rainfall time and depth
                    for minute, depth in zip(df_g.elapsedTime, df_g.accDepth):
                        f.write(f'{minute:.2f}     {depth:.4f}\n')

                    f.write('END\n\n')

            f.close()


def write_pre(pre_folder, df, df_rain, df_sat, watershed):

    """ if soil moisture available for different gauges, then add selection for gauge
        in this function, average soil moisture is used when it is not available.
        users can choose other values if needed. """

    logging.info('\n\n===== Write .pre files =====')

    df_xy = pd.read_csv(
        f'{os.path.dirname(__file__)}\inputs_wg\WGEW_128gauge_locations.csv')

    avgsm = df_sat.obsSm.mean()

    for event in df.event:

        print(f'create .pre file for event {event}')

        df_ = df_rain.loc[df_rain.event==event, :]

        if len(df_) > 0:

            preOut = f'{event}.pre'
            f = open(f'{pre_folder}/{preOut}', 'w')
            f.write(f'! {len(df_rain.gauge.unique())} gauge(s)\n')
            f.write(f'! {len(df_.gauge.unique())} gauge(s) with rainfall greater than 0\n')
            f.write(f'! Rainfall Start at: {df_.timeStamp.min()}\n\n')

            for gauge in df_rain.gauge.unique():  # use all gauges in df_rain

                X = df_xy.loc[

                    (df_xy.Gage==gauge) & (df_xy.Watershed==watershed), 'East'].values[0]
                Y = df_xy.loc[
                    (df_xy.Gage==gauge) & (df_xy.Watershed==watershed), 'North'].values[0]

                SAT = df_sat[df_sat.event==event].obsSm.values[0]
                if math.isnan(SAT):
                    SAT = avgsm
                    f.write(f'! Estimated Initial Soil Moisture at gauge {gauge}\n')

                df_g = df_.loc[df_.gauge==gauge, ['elapsedTime', 'accDepth']]

                # ----- added 20230328, to include gauges with 0 rain by creating df_g
                if len(df_g) == 0:
                    df_g = pd.DataFrame(data=[[0, 0],[df_.elapsedTime.max().total_seconds()/60, 0]],
                                        columns=['elapsedTime', 'accDepth'])
                else:
                    # Convert elapsedTime to minutes if it's a timedelta
                    if pd.api.types.is_timedelta64_dtype(df_g.elapsedTime):
                        df_g['elapsedTime'] = df_g.elapsedTime.dt.total_seconds()/60

                # ----- added on 202208(LH): some gauges contains duplicated rainfall rates
                if sum(df_g.duplicated()) > 0:
                    df_g = df_g.drop_duplicates()
                    logging.info(f'duplicated rainfall timestamps/rates removed for {event}')

                # ----- added on 202209(WG): if decreasing depth, skip the gauge
                if (df_g.accDepth.shift(1)-df_g.accDepth).max()>0:
                    logging.info(f'decreasing depth value {event} at gauge {gauge}')
                elif (df_g.elapsedTime.shift(1)-df_g.elapsedTime).max()>=0:
                    logging.info(f'time not increasing {event} at gauge {gauge}')
                else:
                    if df_g.elapsedTime.min() != 0.0:
                        df_g.loc[len(df_g), :]= [0,0]
                        df_g.sort_values(by=['elapsedTime'], inplace=True)

                    # ----- write file header, location, sat, n, and variable names
                    f.write(f'! GAUGE #{gauge}\n')
                    f.write(f'\nBEGIN GAUGE  {gauge}\n')
                    f.write(f'X =     {X}\n')
                    f.write(f'Y =     {Y}\n')
                    f.write(f'SAT =   {SAT:.4f}\n')
                    f.write(f'N =     {len(df_g)}\n\n')
                    f.write('TIME     DEPTH ! (mm)\n')

                    # ----- write rainfall time and depth
                    for minute, depth in zip(df_g.elapsedTime, df_g.accDepth):
                        f.write(f'{minute:.2f}     {depth:.4f}\n')

                    f.write('END\n\n')

            f.close()

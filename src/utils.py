import os
import sys
import inspect
import logging
import pandas as pd



def create_dirs(dirlist):

    """ create a list of dicretories if not exist """

    for dir in dirlist:
        if not os.path.exists(dir):
            os.makedirs(dir)


def log_variables(description, vars):

    """ write variable name and values to log file """

    logging.info(description)
    callers_local_vars = inspect.currentframe().f_back.f_locals.items()
    for var in vars:
        logging.info([f'{var_name}: {var}'
            for var_name, var_val in callers_local_vars if var_val is var][0])
    logging.info('\n\n')



def create_loginfo_file(logname, script_goal, t0):

    """ create a log file (level=INFO); print script location and goals """

    logging.basicConfig(filename=logname, level=logging.INFO,
        format='%(message)s', filemode='w')

    script_loc = sys.argv[0]
    msg = (
        'Please turn off the option of "wrap text" to view.\n'
        'This is a log file generated with the following script:\n'
        f'{script_loc}\n\nObjectives:\n{script_goal}\n\nStarted at: {t0}\n\n')
    logging.info(msg)



def create_enter_wspace(wspace):

    """ create a workspace and enter """

    if not os.path.exists(wspace):
        os.makedirs(wspace)
    os.chdir(wspace)



def reduce_df_size(df):

    """ this function reduces the memory usage
        by changing data types in a dataframe, without changing values """

    optimized_df = df.copy()
    df_int = df.select_dtypes(include=['int64'])
    df_float = df.select_dtypes(include=['float'])
    converted_int = df_int.apply(pd.to_numeric, downcast='unsigned')
    converted_float = df_float.apply(pd.to_numeric,downcast='float')
    optimized_df[converted_int.columns] = converted_int
    optimized_df[converted_float.columns] = converted_float

    return optimized_df



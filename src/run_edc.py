from get_gauges import get_gauges
from edc_dap import edc_dap


def main():

	out = 'testrun'
	flume = 104


	rainHr = 12
	rainSepHr = 8
	runoffAggHr = 8
	runTooLateHr = 8

	watershed = 63
	rainTooLow = 0.01*25.4
	runoffTooLow = 0.003

	digital_only = False
	
	start_date = None
	end_date = None

	# start_date = '2000-01-01'
	# end_date = '2010-12-31'

	gauges = get_gauges(flume)

	edc_dap(watershed, flume, gauges, out, runoffAggHr, rainSepHr, rainHr,
        runoffTooLow, rainTooLow, runTooLateHr, digital_only, start_date, end_date)


if __name__ == '__main__':
	main()
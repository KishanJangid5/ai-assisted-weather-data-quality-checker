"""Every threshold the checker uses, in one place, with the reason for it.

The values are deliberately conservative: a flag should be something a person
would agree is a real problem after looking at the evidence in its note.
"""

# --- time -----------------------------------------------------------------
CLOCK_TOL_S = 120          # logger-vs-GPS offsets below 2 min are ignored (data are 10-min means)
GPS_SEGMENT_JUMP_S = 60    # a change in offset bigger than this starts a new clock segment
GAP_MIN_MINUTES = 60       # report missing data only when at least an hour is gone
SOLAR_DELTA_MIN = 40       # sunlight peak this many minutes away from the network = clock/position problem

# --- metadata -------------------------------------------------------------
POSITION_TOL_M = 300       # install-sheet lat/lon vs GPS median; GPS scatter here is a few metres
ALTITUDE_TOL_M = 60        # install-sheet elevation vs GPS altitude
PRESSURE_ELEV_TOL_HPA = 30 # station pressure vs what the listed elevation implies
GPS_BAD_CHECKSUM_FRAC = 0.02  # above 2 % corrupted sentences the GPS link deserves a look

# --- single-station -------------------------------------------------------
RANGES = {                 # physically possible values for a mid-latitude land station
    "temp_c": (-50.0, 50.0),
    "rh_pct": (0.5, 101.0),     # 101: allow one unit of sensor overshoot
    "pressure_hpa": (500.0, 1100.0),
    "wind_kmh": (0.0, 250.0),
    "wind_dir_deg": (0.0, 360.0),
    "rain_mm": (0.0, 60.0),
    "ghi_wm2": (0.0, 1500.0),
}
ERROR_CODES = {            # values loggers write when a sensor is missing or failed
    "temp_c": {85.0, -40.0, -127.0, -999.0, -9999.0},  # 85 = DS18B20 power-on value, -127 = no sensor
    "*": {-999.0, -9999.0, 9999.0, 6999.0},
}
SPIKE_JUMP = {"temp_c": 8.0, "rh_pct": 30.0, "pressure_hpa": 4.0}   # one-reading jump that comes straight back
STUCK_HOURS = {            # identical readings this long while the neighbours keep changing
    "temp_c": 3.0, "rh_pct": 3.0, "pressure_hpa": 3.0,
    "wind_kmh": 2.0, "wind_dir_deg": 2.0, "ghi_wm2": 1.0,
}
STUCK_NEIGHBOUR_RANGE = {"temp_c": 2.0, "rh_pct": 10.0, "pressure_hpa": 1.5,
                         "wind_kmh": 5.0, "wind_dir_deg": 45.0, "ghi_wm2": 100.0}

# --- neighbour comparison -------------------------------------------------
MIN_NEIGHBOURS = 3
LAPSE_C_PER_M = 0.0065     # standard atmosphere temperature lapse rate
PRESSURE_STEP_HPA = 1.5    # good barometers agree to ~0.5 hPa; 1.5 is clearly a step
WIND_RATIO_STEP = 1.3      # a 30 % change in the station/neighbour wind ratio, lasting 2+ days
TEMP_DAY_BIAS_STEP_C = 1.0 # change in (daytime - night) difference to neighbours
TEMP_OFFSET_STEP_C = 1.5   # whole-day step in temperature difference
RH_STEP_PCT = 10.0         # step in humidity difference to neighbours
RH_STUCK_HIGH = 98.0       # station reads saturated ...
RH_NEIGHBOUR_DRY = 85.0    # ... while the neighbours' median is below this
GHI_RATIO_STEP = 1.4       # change in station/neighbour sunlight ratio
ABRUPT_FRACTION = 0.6      # a sensor step happens within hours; weather changes are gradual
RAIN_WET_DAY_MM = 3.0      # neighbours' median daily total that counts as a clearly wet day
RAIN_BURST_MM = 5.0        # 10-min total that needs support from neighbours to be believed
RAIN_LOCAL_MM = 5.0        # daily total at one station while neighbours stayed dry
SNOW_TEMP_C = -2.0         # "rain" tipping in air colder than this was almost certainly snow
SNOW_DAY_MM = 5.0          # only report snowy spells big enough to matter for a monthly total
HIGH_STATION_M = 500       # a station this far above the network median gets elevation "keep" notes

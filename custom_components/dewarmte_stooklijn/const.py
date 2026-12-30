DOMAIN = "dewarmte_stooklijn"

# ---- bronsensoren ----
CONF_OUTDOOR = "outdoor_sensor"
CONF_ROOM = "room_sensor"
CONF_SUPPLY = "supply_sensor"
CONF_RETURN = "return_sensor"
CONF_TARGET = "target_sensor"
CONF_HEAT_POWER = "heat_power_sensor"
CONF_HEAT_ENERGY = "heat_energy_sensor"
CONF_ELEC_POWER = "elec_power_sensor"
CONF_ELEC_ENERGY = "elec_energy_sensor"
SENSOR_KEYS = (CONF_OUTDOOR, CONF_ROOM, CONF_SUPPLY, CONF_RETURN, CONF_TARGET,
               CONF_HEAT_POWER, CONF_HEAT_ENERGY, CONF_ELEC_POWER, CONF_ELEC_ENERGY)

# ---- stooklijn-entiteiten DeWarmte (leeg = automatisch zoeken) ----
CONF_CURVE_S1_OUT = "curve_s1_outside"
CONF_CURVE_S1_SUP = "curve_s1_supply"
CONF_CURVE_S2_OUT = "curve_s2_outside"
CONF_CURVE_S2_SUP = "curve_s2_supply"
CONF_CURVE_FIXED = "curve_fixed"
CONF_CURVE_MODE = "curve_mode"
CONF_CURVE_REDETECT = "curve_redetect"
CURVE_KEYS = (CONF_CURVE_S1_OUT, CONF_CURVE_S1_SUP, CONF_CURVE_S2_OUT, CONF_CURVE_S2_SUP,
              CONF_CURVE_FIXED, CONF_CURVE_MODE)
CURVE_REQUIRED = (CONF_CURVE_S1_OUT, CONF_CURVE_S1_SUP, CONF_CURVE_S2_OUT, CONF_CURVE_S2_SUP)

DEWARMTE_PLATFORM = "dewarmte"
CURVE_SUFFIXES = {
    CONF_CURVE_S1_OUT: "_heat_curve_s1_outside_temperature",
    CONF_CURVE_S1_SUP: "_heat_curve_s1_target_temperature",
    CONF_CURVE_S2_OUT: "_heat_curve_s2_outside_temperature",
    CONF_CURVE_S2_SUP: "_heat_curve_s2_target_temperature",
    CONF_CURVE_FIXED: "_heat_curve_fixed_temperature",
}

# ---- analyse ----
CONF_ADVICE_MODE = "advice_mode"
ADVICE_MODES = ("efficient", "weinig_starts")
CONF_DAYS = "days"
CONF_CHART_DAYS = "chart_days"
CONF_EMITTER = "emitter_type"
CONF_TARGET_ROOM = "target_room_temp"
CONF_MARGIN = "margin"
CONF_DESIGN_TEMP = "design_temp"
CONF_FOOT_TEMP = "foot_temp"
CONF_MIN_SUPPLY = "min_supply"
CONF_MAX_SUPPLY = "max_supply"
CONF_MIN_MODULATION = "min_modulation_w"
CONF_HP_MODEL = "heat_pump_model"
HP_MODELS = ("auto", "mp", "ao", "anders")

# ---- geavanceerd ----
CONF_MOD_PERCENTILE = "modulation_percentile"
CONF_EMITTER_N = "emitter_exponent"
CONF_PENDEL_DT = "pendel_dt"
CONF_MIN_RUN_HEAT = "min_running_heat_w"
CONF_MIN_RUN_ELEC = "min_running_elec_w"
CONF_EXCLUDE_ABOVE = "exclude_supply_above"
CONF_MIN_DAYS = "min_days"
CONF_MIN_DAY_HOURS = "min_day_hours"
CONF_MAX_DAY_TEMP = "max_day_temp"
CONF_MIN_EMITTER_HOURS = "min_emitter_hours"
CONF_INTERVAL = "update_hours"

EMITTERS = {"vloer": 1.1, "gemengd": 1.2, "lt_radiator": 1.25, "radiator": 1.3, "convector": 1.4}

POWER_FACTOR = {"W": 1.0, "kW": 1000.0, "MW": 1e6}
ENERGY_FACTOR = {"Wh": 1.0, "kWh": 1000.0, "MWh": 1e6}

DEFAULTS = {
    CONF_ADVICE_MODE: "efficient",
    CONF_DAYS: 60,
    CONF_CHART_DAYS: 0,
    CONF_EMITTER: "radiator",
    CONF_TARGET_ROOM: 0.0,
    CONF_MARGIN: 1.0,
    CONF_DESIGN_TEMP: -10.0,
    CONF_FOOT_TEMP: 15.0,
    CONF_MIN_SUPPLY: 20.0,
    CONF_MAX_SUPPLY: 55.0,
    CONF_MIN_MODULATION: 0.0,
    CONF_HP_MODEL: "auto",
    CONF_MOD_PERCENTILE: 10,
    CONF_EMITTER_N: 0.0,
    CONF_PENDEL_DT: 0.5,
    CONF_MIN_RUN_HEAT: 300.0,
    CONF_MIN_RUN_ELEC: 80.0,
    CONF_EXCLUDE_ABOVE: 0.0,
    CONF_MIN_DAYS: 7,
    CONF_MIN_DAY_HOURS: 20,
    CONF_MAX_DAY_TEMP: 16.0,
    CONF_MIN_EMITTER_HOURS: 12,
    CONF_INTERVAL: 6,
}

DEVICE_NAME = "DeWarmte Stooklijnanalyse"
MANUFACTURER = "Home Assistant (berekend)"

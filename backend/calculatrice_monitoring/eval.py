# ruff: noqa: N802  # (N802=Function name should be lowercase)
# ruff: noqa: PLC2401  # (PLC2401=Function name contains a non-ASCII character)
import collections
import enum
import traceback
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

import scipy
from geonature.utils.env import db
from gn_module_monitoring.config.repositories import get_config
from gn_module_monitoring.monitoring.models import (
    TMonitoringModules,
    TMonitoringObservations,
    TMonitoringSites,
    TMonitoringSitesGroups,
    TMonitoringVisits,
)
from marshmallow import ValidationError

from calculatrice_monitoring.framework import (
    EntityTree,
    Group,
    IndicatorError,
    MonitoringCollection,
    Observation,
    ProtocolConfig,
    Scope,
    Site,
    Visit,
    create_monitoring_collection,
    gn_add,
    gn_divide,
    gn_extract,
    gn_mean,
    gn_median,
    gn_multiply,
    gn_substract,
    gn_sum,
)
from calculatrice_monitoring.models import (
    Indicator,
    ReferenceTable,
    VizBlockConfig,
    VizBlockScope,
    VizBlockType,
)
from calculatrice_monitoring.schemas import HeadersAndRowsSchema, VizDataSchema


def _get_props_from_model_instance(config, model_instance):
    props_dict = {}
    specific_props = config["specific"]
    data = model_instance.data if model_instance.data else {}
    for prop_key, _ in specific_props.items():
        props_dict[prop_key] = data.get(prop_key)
    return props_dict


def get_protocol_config(protocol: TMonitoringModules) -> ProtocolConfig:
    full_config = get_config(protocol.module_code)
    properties = {
        level: list(full_config[level]["specific"].keys())
        for level in ["sites_group", "site", "visit", "observation"]
    }
    return ProtocolConfig(**properties)


def build_entity_tree_from_monitoring_objects(
    protocol: TMonitoringModules,
    group: TMonitoringSitesGroups,
    sites: list[TMonitoringSites],
    visits: list[TMonitoringVisits],
    observations: list[TMonitoringObservations],
) -> EntityTree:
    config = get_config(protocol.module_code)

    def monitoring_object_to_dict(level, obj, fields) -> dict:
        row = {field: getattr(obj, field) for field in fields}
        row["specifics"] = _get_props_from_model_instance(config[level], obj)
        return row

    return EntityTree(
        group=monitoring_object_to_dict(
            "sites_group", group, ["id_sites_group", "sites_group_name"]
        ),
        sites=[
            monitoring_object_to_dict(
                "site", site, ["id_base_site", "id_sites_group", "base_site_name"]
            )
            for site in sites
        ],
        visits=[
            monitoring_object_to_dict(
                "visit", visit, ["id_base_visit", "id_base_site", "visit_date_min"]
            )
            for visit in visits
        ],
        observations=[
            monitoring_object_to_dict(
                "observation", observation, ["id_observation", "id_base_visit", "cd_nom"]
            )
            for observation in observations
        ],
    )


@dataclass
class Campaign:
    start_date: datetime
    end_date: datetime


class CampaignVars:
    def __init__(self, vars):
        for name, value in vars.items():
            setattr(self, name, value)


class CampaignResult:
    def __init__(self, start_date, end_date, vars):
        self.start_date = start_date
        self.end_date = end_date
        self.vars = CampaignVars(vars)


@dataclass
class VizDataset:
    label: str
    data: list[Decimal]


@dataclass
class VizData:
    datasets: list[VizDataset]
    labels: list[str]


# --- VISUALIZE FUNCTION AND SUB-FUNCTIONS ---


def create_monitoring_collections(
    protocol: TMonitoringModules,
    observations: list[Observation],
    visits: list[Visit],
    sites: list[Site],
) -> dict[Scope, MonitoringCollection]:
    protocol_config = get_protocol_config(protocol)
    return {
        Scope.OBSERVATION: create_monitoring_collection(
            protocol_config=protocol_config, entities=observations, scope=Scope.OBSERVATION
        ),
        Scope.VISIT: create_monitoring_collection(
            protocol_config=protocol_config, entities=visits, scope=Scope.VISIT
        ),
        Scope.SITE: create_monitoring_collection(
            protocol_config=protocol_config, entities=sites, scope=Scope.SITE
        ),
    }


class UnexpectedIndicatorErrorScope(enum.Enum):
    campaign = "campaign"
    overview = "overview"
    statistical_tests = "statistical_tests"


class UnexpectedIndicatorError(Exception):
    def __init__(self, *args, scope: UnexpectedIndicatorErrorScope):
        self.scope = scope
        super().__init__(*args)


class VisualizationConfigError(Exception):
    pass


class VisualizationErrorType(enum.Enum):
    public = "public"
    internal = "internal"


def create_context(
    group: Group,
    collections: dict[Scope, MonitoringCollection],
    reference_tables: list[ReferenceTable],
) -> dict:
    context = {}
    context["gn_mean"] = gn_mean
    # context["create_abondance_perc"] = create_abondance_perc
    context["observations"] = collections[Scope.OBSERVATION]
    context["visites"] = collections[Scope.VISIT]
    context["sites"] = collections[Scope.SITE]
    context["group"] = group
    context["gn_median"] = gn_median
    context["gn_sum"] = gn_sum
    context["gn_add"] = gn_add
    context["Scope"] = Scope
    context["gn_extract"] = gn_extract
    context["gn_add"] = gn_add
    context["gn_substract"] = gn_substract
    context["gn_multiply"] = gn_multiply
    context["gn_divide"] = gn_divide
    context["IndicatorError"] = IndicatorError
    for rf in reference_tables:
        context[rf.code] = rf
    return context


def create_overview_context(campaign_results):
    context = {}
    context["campaigns"] = campaign_results
    context["gn_mean"] = gn_mean
    context["gn_median"] = gn_median
    context["gn_sum"] = gn_sum
    context["Scope"] = Scope
    context["gn_extract"] = gn_extract
    context["IndicatorError"] = IndicatorError
    return context


def create_statistical_tests_context(campaign_results):
    context = {}
    context["campaigns"] = campaign_results
    context["gn_mean"] = gn_mean
    context["gn_median"] = gn_median
    context["gn_sum"] = gn_sum
    context["Scope"] = Scope
    context["gn_extract"] = gn_extract
    context["IndicatorError"] = IndicatorError
    context["collections"] = collections
    context["scipy"] = scipy
    return context


def evaluate(code, context):
    global_context = context
    local_context = {}
    exec(code, global_context, local_context)
    return local_context


def _truncate(value):
    return value.quantize(Decimal(".00"), rounding=ROUND_HALF_UP)


def format_numbers(data):
    """Recursively round decimal numbers (Decimal and float) to 2 decimal places.

    Dicts, lists and tuples are traversed; integers, strings and any other value are
    returned untouched. The input is never mutated.
    """
    if isinstance(data, dict):
        return {key: format_numbers(value) for key, value in data.items()}
    if isinstance(data, list):
        return [format_numbers(item) for item in data]
    if isinstance(data, tuple):
        return tuple(format_numbers(item) for item in data)
    if isinstance(data, float):
        decimal = Decimal(str(data))
        return _truncate(decimal) if decimal.is_finite() else data
    if isinstance(data, Decimal) and data.is_finite():
        return _truncate(data)
    return data


def convert_datasets_to_table_data(viz_data: VizData):
    headers = [""]
    columns = []
    for ds in viz_data["datasets"]:
        headers.append(ds["label"])
        # columns.append(map(_truncate, ds["data"]))
        columns.append(ds["data"])
    rows = [list(row) for row in zip(viz_data["labels"], *columns)]
    return {
        "headers": headers,
        "rows": rows,
    }


def get_vizblock_variable_value(
    vizblock_config: VizBlockConfig, variables: dict, variable_name: str
):
    try:
        return variables[variable_name]
    except KeyError as error:
        raise VisualizationConfigError(
            f"Configured variable '{variable_name}' "
            f"for visualization block '{vizblock_config.title}' does not exist."
        ) from error


def prepare_table_vizblock_data(vizblock_config: VizBlockConfig, variables: dict):
    varname = vizblock_config.params["variable"]
    raw_data = get_vizblock_variable_value(vizblock_config, variables, varname)
    clean_data = None
    try:
        clean_data = VizDataSchema().load(raw_data)
    except ValidationError:
        pass
    if clean_data:
        return convert_datasets_to_table_data(clean_data)
    try:
        clean_data = HeadersAndRowsSchema().load(raw_data)
    except ValidationError as error:
        raise VisualizationConfigError(
            f"The visualization block '{vizblock_config.title} of type table "
            "received a value which is neither to the format datasets+labels "
            "nor to the format datasets+rows."
        ) from error
    return clean_data


def build_viz_blocks(variables, indicator, scope=VizBlockScope.campaign):
    viz_config = db.session.scalars(
        db.select(VizBlockConfig).filter(
            VizBlockConfig.id_indicator == indicator.id_indicator,
            VizBlockConfig.scope == scope,
        )
    ).all()
    viz_blocks = []
    for viz_conf_item in viz_config:
        vizblock_type = viz_conf_item.type
        data = None
        try:
            if vizblock_type == VizBlockType.scalar:
                varname = viz_conf_item.params["variable"]
                value = get_vizblock_variable_value(viz_conf_item, variables, varname)
                try:
                    data = {"figure": value.values[0].value}
                except AttributeError:
                    data = {"figure": float(value)}
            elif vizblock_type == VizBlockType.bar_chart:
                varname = viz_conf_item.params["variable"]
                raw_data = get_vizblock_variable_value(viz_conf_item, variables, varname)
                data = VizDataSchema().load(raw_data)
            elif vizblock_type == VizBlockType.line_chart:
                varname = viz_conf_item.params["variable"]
                raw_data = get_vizblock_variable_value(viz_conf_item, variables, varname)
                data = VizDataSchema().load(raw_data)
            elif vizblock_type == VizBlockType.table:
                data = prepare_table_vizblock_data(viz_conf_item, variables)
            else:
                raise Exception(f"not implemented viz block type {vizblock_type}")
        except ValidationError as err:
            raise VisualizationConfigError(
                'Il y a une erreur dans le format de la variable du bloc de visualisation "'
                f'{viz_conf_item.title}" de type "{viz_conf_item.type.name}": {err.messages_dict}'
            ) from err
        viz_blocks.append(
            {
                "type": viz_conf_item.type.value,
                "title": viz_conf_item.title,
                "info": viz_conf_item.info,
                "description": viz_conf_item.description,
                "data": format_numbers(data),
            }
        )
    return viz_blocks


def _get_error_line_number(error: Exception) -> int:
    """Return the line number of the last frame of indicator code
    in the given exception's traceback."""
    tb = error.__traceback__
    lineno = tb.tb_lineno
    stack_summary = traceback.extract_tb(tb)
    for frame_summary in stack_summary:
        if frame_summary.filename == "<string>":
            lineno = frame_summary.lineno
    return lineno


def evaluate_campaign(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaign: Campaign
):
    code = indicator.source_code

    monitoring_sites = db.session.scalars(
        db.select(TMonitoringSites).filter(
            TMonitoringSites.id_sites_group == monitoring_sites_group.id_sites_group
        )
    ).all()

    sites_ids = [site.id_base_site for site in monitoring_sites]

    visits_query = (
        db.select(TMonitoringVisits)
        .filter(TMonitoringVisits.id_base_site.in_(sites_ids))
        .filter(TMonitoringVisits.visit_date_min >= campaign.start_date)
        .filter(TMonitoringVisits.visit_date_min <= campaign.end_date)
    )
    monitoring_visits = db.session.scalars(visits_query).unique().all()

    observations_query = db.select(TMonitoringObservations).filter(
        TMonitoringObservations.id_base_visit.in_(
            [visit.id_base_visit for visit in monitoring_visits]
        )
    )
    monitoring_observations = db.session.scalars(observations_query).all()

    entity_tree = build_entity_tree_from_monitoring_objects(
        indicator.protocol,
        monitoring_sites_group,
        monitoring_sites,
        monitoring_visits,
        monitoring_observations,
    )
    group = entity_tree.group
    sites = entity_tree.sites
    visits = entity_tree.visits
    observations = entity_tree.observations

    collections = create_monitoring_collections(indicator.protocol, observations, visits, sites)
    context = create_context(group, collections, indicator.reference_tables)
    try:
        variables = evaluate(code, context)
    except IndicatorError:
        # Expected error continue
        raise
    except Exception as error:
        raise UnexpectedIndicatorError(scope=UnexpectedIndicatorErrorScope.campaign) from error
    return variables


def visualize_campaign(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaign: Campaign
):
    variables = evaluate_campaign(indicator, monitoring_sites_group, campaign)
    return build_viz_blocks(variables, indicator)


def visualize_overview(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaigns: list[Campaign]
):
    campaign_results = []
    for campaign in campaigns:
        campaign_results.append(
            CampaignResult(
                start_date=campaign.start_date,
                end_date=campaign.end_date,
                vars=evaluate_campaign(indicator, monitoring_sites_group, campaign),
            )
        )
    context = create_overview_context(campaign_results)
    try:
        variables = evaluate(indicator.overview_source_code, context)
    except IndicatorError:
        # Expected error continue
        raise
    except Exception as error:
        raise UnexpectedIndicatorError(scope=UnexpectedIndicatorErrorScope.overview) from error
    return build_viz_blocks(variables, indicator, scope=VizBlockScope.overview)


def visualize_statistical_tests(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaigns: list[Campaign]
):
    campaign_results = []
    for campaign in campaigns:
        campaign_results.append(
            CampaignResult(
                start_date=campaign.start_date,
                end_date=campaign.end_date,
                vars=evaluate_campaign(indicator, monitoring_sites_group, campaign),
            )
        )
    context = create_statistical_tests_context(campaign_results)
    try:
        variables = evaluate(indicator.statistical_tests_source_code, context)
    except IndicatorError:
        # Expected error continue
        raise
    except Exception as error:
        raise UnexpectedIndicatorError(
            scope=UnexpectedIndicatorErrorScope.statistical_tests
        ) from error
    return build_viz_blocks(variables, indicator, scope=VizBlockScope.statistical_tests)


def visualize(
    indicator: Indicator,
    monitoring_sites_group: TMonitoringSitesGroups,
    campaigns: list[Campaign],
    viz_type: str,
):
    try:
        if viz_type == "campaign":
            viz_blocks = visualize_campaign(indicator, monitoring_sites_group, campaigns[0])
        elif viz_type == "overview":
            viz_blocks = visualize_overview(indicator, monitoring_sites_group, campaigns)
        elif viz_type == "statisticalTests":
            viz_blocks = visualize_statistical_tests(indicator, monitoring_sites_group, campaigns)
    except IndicatorError as error:
        return {
            "error": {"type": VisualizationErrorType.public.value, "message": str(error)},
            "vizBlocks": [],
        }
    except UnexpectedIndicatorError as error:
        cause = error.__cause__
        scope = error.scope
        error_type = type(cause).__name__
        error_message = str(cause)
        error_line_number = _get_error_line_number(cause)
        message = f"{error_type}: {error_message} at line {error_line_number} of {scope.name}"
        return {
            "error": {
                "type": VisualizationErrorType.internal.value,
                "message": message,
            },
            "vizBlocks": [],
        }
    except VisualizationConfigError as error:
        return {
            "error": {
                "type": VisualizationErrorType.internal.value,
                "message": str(error),
            },
            "vizBlocks": [],
        }

    return {
        "error": None,
        "vizBlocks": viz_blocks,
    }

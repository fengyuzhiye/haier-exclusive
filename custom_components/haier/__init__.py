import asyncio
import logging
import time
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, SUPPORTED_PLATFORMS, FILTER_TYPE_EXCLUDE, FILTER_TYPE_INCLUDE
from .core.client import HaierClient, HaierClientException, TokenInfo
from .core.config import AccountConfig, DeviceFilterConfig, EntityFilterConfig
from .core.device_gateway import HaierDeviceGateway
from .core.event import EVENT_DEVICE_CONTROL, fire_event
import voluptuous as vol
from homeassistant.helpers import config_validation as cv

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    hass.data.setdefault(DOMAIN, {
        'devices': [],
        'cancel_token_updater': None,
        'gateway_task': None,
    })

    # 定时更新token
    hass.data[DOMAIN]['cancel_token_updater'] = await token_updater(hass, entry)

    account_cfg = AccountConfig(hass, entry)
    client = HaierClient(hass, account_cfg.client_id, account_cfg.token)

    devices = await client.get_devices()
    _LOGGER.info('共获取到{}个设备'.format(len(devices)))
    hass.data[DOMAIN]['devices'] = devices

    # 调试服务：直接下发原始属性（用于研究设备协议，默认不调用）
    async def async_raw_command(call):
        device_id = call.data.get('device_id')
        attributes = call.data.get('attributes')
        fire_event(hass, EVENT_DEVICE_CONTROL, {
            'deviceId': device_id,
            'attributes': attributes,
        })
        _LOGGER.info('[OBS] raw_command device=%s attrs=%s', device_id, attributes)
        return {'sent': {'deviceId': device_id, 'attributes': attributes}}

    hass.services.async_register(
        DOMAIN, 'raw_command', async_raw_command,
        schema=vol.Schema({
            vol.Required('device_id'): cv.string,
            vol.Required('attributes'): vol.Any(dict, list),
        }),
    )

    # 彻底版：按“程序名”启动（自动解析编号、开机、设程序、校验、启动）
    async def async_start_program(call):
        device_id = str(call.data.get('device_id', '')).lower()
        program = call.data.get('program')
        devices = hass.data[DOMAIN].get('devices') or []
        dev = next((d for d in devices if str(d.id).lower() == device_id), None)
        if dev is None:
            return {'ok': False, 'error': 'device not found: ' + device_id}

        # 从设备自己的数字模型解析“程序名 -> 编号”，洗衣机/干衣机各自不同
        try:
            attrs = await dev._client.get_digital_model_from_cache(dev)
        except Exception as err:
            return {'ok': False, 'error': 'read model failed: ' + repr(err)}
        prog_attr = next((a for a in attrs if a.get('name') == 'unifiedProgramSettings'), None)
        if not prog_attr:
            return {'ok': False, 'error': 'unifiedProgramSettings not supported by this device'}
        mapping = {i.get('desc'): str(i.get('data')) for i in prog_attr.get('valueRange', {}).get('dataList', [])}
        if program not in mapping:
            return {'ok': False, 'error': 'unsupported program: %s' % program, 'supported': sorted(mapping.keys())}
        pid = mapping[program]

        # 已知机型限制：干衣机（GA 系列）固件不接受这两个程序
        model = str(getattr(dev, 'product_name', '') or '').upper()
        if model.startswith('GA') and program in ('除毛洗', '床单'):
            return {'ok': False, 'error': 'program not supported by this dryer: ' + program}

        # 设备忙碌保护：运行中不允许切程序/启动
        try:
            from homeassistant.helpers import entity_registry as _er2
            reg2 = _er2.async_get(hass)
            uid2 = '{}.{}_{}'.format(DOMAIN, str(dev.id).lower(), 'cyclePhase').lower()
            eid2 = reg2.async_get_entity_id('sensor', DOMAIN, uid2)
            cph = hass.states.get(eid2).state if eid2 else None
        except Exception:
            cph = None
        if cph and cph not in ('待机/未启动', '待机状态', 'unknown', 'unavailable', ''):
            return {'ok': False, 'error': 'device busy: ' + str(cph)}

        # 保证开机
        fire_event(hass, EVENT_DEVICE_CONTROL, {'deviceId': dev.id, 'attributes': {'onOffStatus': True}})
        await asyncio.sleep(3.0)
        # 写程序
        fire_event(hass, EVENT_DEVICE_CONTROL, {'deviceId': dev.id, 'attributes': {'unifiedProgramSettings': pid}})
        await asyncio.sleep(2.0)

        # 回读校验：确认设备真的接受了该程序，避免“设了却跑别的程序”
        try:
            from homeassistant.helpers import entity_registry as _er
            reg = _er.async_get(hass)
            uid = '{}.{}_{}'.format(DOMAIN, str(dev.id).lower(), 'unifiedProgramSettings').lower()
            eid = reg.async_get_entity_id('sensor', DOMAIN, uid)
            current = hass.states.get(eid).state if eid else None
        except Exception:
            current = None
        if current is not None and current != program:
            _LOGGER.warning('[OBS] start_program rejected device=%s want=%s got=%s', dev.id, program, current)
            return {'ok': False, 'error': 'device rejected program: %s -> %s' % (program, current)}

        # 启动
        fire_event(hass, EVENT_DEVICE_CONTROL, {'deviceId': dev.id, 'attributes': {'runningMode': '1'}})
        _LOGGER.info('[OBS] start_program device=%s program=%s id=%s verified=%s', dev.id, program, pid, current)
        return {'ok': True, 'device_id': dev.id, 'program': program, 'program_id': pid, 'verified': current}

    try:
        from homeassistant.core import SupportsResponse as _SupportsResponse
        _start_kwargs = {'supports_response': _SupportsResponse.OPTIONAL}
    except Exception:
        _start_kwargs = {}
    hass.services.async_register(
        DOMAIN, 'start_program', async_start_program,
        schema=vol.Schema({
            vol.Required('device_id'): cv.string,
            vol.Required('program'): cv.string,
        }),
        **_start_kwargs
    )

    # 启动网关
    gateway = HaierDeviceGateway(hass, client, account_cfg.token)
    hass.data[DOMAIN]['gateway_task'] = hass.async_create_background_task(
        gateway.connect(devices),
        'haier-gateway'
    )

    await hass.config_entries.async_forward_entry_setups(entry, SUPPORTED_PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(entry_update_listener))

    return True

async def token_updater(hass: HomeAssistant, entry: ConfigEntry):
    """
    token更新器
    :param hass:
    :param entry:
    :return:
    """
    async def try_update_token():
        """
        尝试刷新token，刷新成功返回True，如refresh_token无效则会抛出异常
        :return:
        """
        _LOGGER.debug("try update token...")

        cfg = AccountConfig(hass, entry)
        client = HaierClient(hass, cfg.client_id, cfg.token)

        token_valid = True
        try:
            await client.get_user_info()
        except HaierClientException:
            token_valid = False

        # token有效且里过期时间大于1天时不更新token
        if token_valid and cfg.expires_at - int(time.time()) > 86400:
            return False

        token_info = await client.refresh_token(cfg.refresh_token)
        cfg.token = token_info.token
        cfg.refresh_token = token_info.refresh_token
        cfg.expires_at = int(time.time()) + token_info.expires_in
        cfg.save()

        return True

    async def task(now):
        try:
            if await try_update_token():
                _LOGGER.info('token refreshed, reload integration...')
                await hass.config_entries.async_reload(entry.entry_id)
            else:
                _LOGGER.debug('token is valid')
        except Exception:
            _LOGGER.exception('token update failed')

    # 手动执行一次更新
    await try_update_token()

    # 每1小时检查一次token有效性，若token刷新则重载集成
    return async_track_time_interval(hass, task, timedelta(hours=1))

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry):
    if not await hass.config_entries.async_unload_platforms(entry, SUPPORTED_PLATFORMS):
        return False

    # 停止token更新
    if hass.data[DOMAIN]['cancel_token_updater']:
        hass.data[DOMAIN]['cancel_token_updater']()
        _LOGGER.info('token updater stopped')

    # 断开网关
    if hass.data[DOMAIN]['gateway_task']:
        hass.data[DOMAIN]['gateway_task'].cancel()
        _LOGGER.info('gateway task cancelled')

    del hass.data[DOMAIN]

    return True


async def entry_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    _LOGGER.info('reload haier integration...')
    await hass.config_entries.async_reload(entry.entry_id)

async def async_remove_config_entry_device(hass: HomeAssistant, config: ConfigEntry, device: DeviceEntry) -> bool:
    device_id = list(device.identifiers)[0][1]

    _LOGGER.info('Device [{}] removing...'.format(device_id))

    for device in hass.data[DOMAIN]['devices']:
        if device.id.lower() == device_id:
            target_device = device
            break
    else:
        _LOGGER.error('Device [{}] not found'.format(device_id))
        return False

    cfg = DeviceFilterConfig(hass, config)
    if cfg.filter_type == FILTER_TYPE_EXCLUDE:
        cfg.add_device(target_device.id)
    else:
        cfg.remove_device(target_device.id)

    cfg.save()

    _LOGGER.info('Device [{}] removed'.format(device_id))

    return True

async def async_register_entity(hass: HomeAssistant, entry: ConfigEntry, async_add_entities, platform, setup) -> None:
    entities = []
    for device in hass.data[DOMAIN]['devices']:
        if DeviceFilterConfig.is_skip(hass, entry, device.id):
            continue

        for attribute in device.attributes:
            if attribute.platform != platform:
                continue

            if EntityFilterConfig.is_skip(hass, entry, device.id, attribute.key):
                continue

            entities.append(setup(device, attribute))

    async_add_entities(entities)

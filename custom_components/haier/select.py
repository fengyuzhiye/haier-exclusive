import asyncio
import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from . import async_register_entity
from .core.attribute import HaierAttribute
from .core.device import HaierDevice
from .entity import HaierAbstractEntity, _trace_debug

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    await async_register_entity(
        hass,
        entry,
        async_add_entities,
        Platform.SELECT,
        lambda device, attribute: HaierSelect(device, attribute)
    )


class HaierSelect(HaierAbstractEntity, SelectEntity):

    _PROGRAM_ID_OVERRIDES = {
        '本地智慧洗': 1,
    }

    def __init__(self, device: HaierDevice, attribute: HaierAttribute):
        super().__init__(device, attribute)

        if 'value_comparison_table' not in attribute.ext.keys():
            raise ValueError('value_comparison_table must exist')

        # 干衣机（GA 系列）固件不支持「除毛洗/床单」这两个程序：
        # 下发后设备会回滚为「混合」，因此从下拉中隐藏，避免误选。
        if attribute.key.lower() == 'unifiedprogramsettings_sel':
            model = str(getattr(device, 'product_name', '') or '').upper()
            if model.startswith('GA'):
                drop = {'除毛洗', '床单'}
                options = getattr(self, '_attr_options', None) or []
                self._attr_options = [o for o in options if o not in drop]

    def _update_value(self):
        data_key = self._attribute.ext.get('data_key', self._attribute.key)
        self._attr_current_option = self._get_value_from_comparison_table(self._attributes_data[data_key])

    def select_option(self, option: str) -> None:
        self.hass.async_create_task(self._async_select_option(option))

    async def async_select_option(self, option: str) -> None:
        await self._async_select_option(option)

    async def _async_select_option(self, option: str) -> None:
        try:
            data_key = self._attribute.ext.get('data_key', self._attribute.key)
            mapped_value = self._get_value_from_comparison_table(option)
            attributes = {data_key: mapped_value}
            self._device.cache_selected_value(data_key, mapped_value)

            _trace_debug('select_option_async_key {} option={} data_key={} mapped={}'.format(
                self._attr_unique_id, option, data_key, mapped_value
            ))

            if data_key.lower() == 'runningmode' and str(mapped_value) == '1':
                await self._async_start_program()
                return

            if self._attribute.key == 'targetLaundryProcedure':
                # 本地程序槽：必须保持 cloudProgSrc=本机(1)、cloudProgId=0。
                # 旧逻辑会把这里强行改成云端(2)并写入 cloudProgId，导致设备去等云端下发，
                # 表现为「在线洗」或直接跳到脱水。
                attributes.update({
                    'cloudProgSrc': '1',
                    'cloudProgId': 0,
                    # 这一条最关键：设备默认「收到组命令就启动」(startProgram=true)，
                    # 选程序就会立刻自启并用旧程序跑起来。选程序时显式关掉，
                    # 让设备只切换程序、保持待机，之后再单独发启动命令。
                    'startProgram': False,
                })
                self._device.cache_selected_value('cloudProgSrc', '1')
                self._device.cache_selected_value('cloudProgId', 0)
                _trace_debug('select_option_async {} option={} localProgramSlot={}'.format(
                    self._attr_unique_id, option, mapped_value
                ))

            if self._attribute.key == 'unifiedClothingMaterial' and str(mapped_value) == '5':
                self._device.cache_selected_value('wetCleaningProgram', True)
                cloud_prog_id = await self._resolve_cloud_prog_id('混合')
                if cloud_prog_id is not None:
                    if isinstance(cloud_prog_id, str) and cloud_prog_id.isdigit():
                        cloud_prog_id = int(cloud_prog_id)
                    self._device.cache_selected_value('cloudProgId', cloud_prog_id)
                    self._device.cache_selected_value('cloudProgSrc', '2')
                    _trace_debug('select_option_async {} option={} cloudProgId={}'.format(
                        self._attr_unique_id, option, cloud_prog_id
                    ))

            _LOGGER.info(
                '[HAIER-OBS] select entity=%s option=%s key=%s mapped=%s cached=%s send=%s',
                self._attr_unique_id, option, self._attribute.key, mapped_value,
                {k: self._device.cached_selected_value(k) for k in (
                    'targetLaundryProcedure', 'cloudProgSrc', 'cloudProgId',
                    'unifiedClothingMaterial', 'wetCleaningProgram')},
                attributes)
            _trace_debug('[OBS] select entity={} key={} option={} mapped={} cached={} send={}'.format(
                self._attr_unique_id, self._attribute.key, option, mapped_value,
                {k: self._device.cached_selected_value(k) for k in (
                    'targetLaundryProcedure', 'cloudProgSrc', 'cloudProgId',
                    'unifiedClothingMaterial', 'wetCleaningProgram')},
                attributes))
            _trace_debug('select_option_async {} option={} mapped={}'.format(self._attr_unique_id, option, mapped_value))
            self._send_command(attributes)

            # 程序选择：设备关机时会忽略写入，但界面仍应保留用户选择，
            # 否则“选完弹回旧程序”，启动时就会跑错程序。
            if 'unifiedProgramSettings' in attributes:
                self._attr_current_option = option
                self.async_write_ha_state()
        except Exception as ex:
            _trace_debug('select_option_async_error {} option={} error={}'.format(
                self._attr_unique_id, option, repr(ex)
            ))
            raise

    async def _async_start_program(self) -> None:
        # 实测（2027-01-01）最终结论：
        # 1) 程序由 unifiedProgramSettings 决定（可在开机待机时写入，见 haier.raw_command）；
        # 2) 启动只需要在开机待机状态下发 runningMode=1；
        # 3) 千万不要带 targetLaundryProcedure：那会把设备拉回该程序槽里未完成的旧程序
        #    （现象就是“设了别的程序却直接去脱水”）。
        _trace_debug('[OBS] start_program -> runningMode=1')
        self._send_command({'runningMode': '1'})

    def _build_start_program_attributes(self) -> dict:
        attributes = {
            'runningMode': '1',
            'onOffStatus': True,
        }

        unified_material = self._device.cached_selected_value('unifiedClothingMaterial')
        if unified_material in (5, '5'):
            self._device.cache_selected_value('wetCleaningProgram', True)

        program_context_keys = (
            'targetLaundryProcedure',
            'cloudProgId',
            'unifiedClothingMaterial',
            'cloudProgSrc',
            'wetCleaningProgram',
        )

        for key in program_context_keys:
            cached_value = self._device.cached_selected_value(key)
            if cached_value is None and key in self._attributes_data:
                cached_value = self._attributes_data[key]

            if cached_value is not None:
                attributes[key] = cached_value

        if 'cloudProgSrc' not in attributes and self._device.cached_selected_value('cloudProgId') is not None:
            attributes['cloudProgSrc'] = '2'

        if 'remotePowerOn' in self._attributes_data:
            attributes['remotePowerOn'] = True

        return attributes

    async def _resolve_cloud_prog_id(self, option: str):
        raw_attributes = await self._device._client.get_digital_model_from_cache(self._device)
        unified_attr = next((attr for attr in raw_attributes if attr.get('name') == 'unifiedProgramSettings'), None)
        if unified_attr and 'valueRange' in unified_attr:
            for item in unified_attr['valueRange'].get('dataList', []):
                if item.get('desc') == option:
                    _trace_debug('resolve_cloud_prog_id option={} data={}'.format(option, item.get('data')))
                    return item.get('data')

        if option in self._PROGRAM_ID_OVERRIDES:
            _trace_debug('resolve_cloud_prog_id fallback option={} data={}'.format(
                option, self._PROGRAM_ID_OVERRIDES[option]
            ))
            return self._PROGRAM_ID_OVERRIDES[option]

        return None

    def _get_value_from_comparison_table(self, value):
        value_comparison_table = self._attribute.ext.get('value_comparison_table', {})
        if str(value) not in value_comparison_table:
            _LOGGER.warning('Device [{}] attribute [{}] value [{}] not recognizable'.format(
                self._device.id, self._attribute.key, value
            ))
            return value

        return value_comparison_table.get(str(value))

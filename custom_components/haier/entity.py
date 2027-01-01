import logging
from abc import ABC, abstractmethod
from pathlib import Path

from homeassistant.helpers.entity import DeviceInfo, Entity

from . import DOMAIN
from .core.attribute import HaierAttribute
from .core.device import HaierDevice
from .core.event import EVENT_DEVICE_DATA_CHANGED, EVENT_DEVICE_CONTROL, \
    EVENT_DEVICE_ONLINE_CHANGED, EVENT_GATEWAY_DISCONNECTED
from .core.event import listen_event, fire_event

_LOGGER = logging.getLogger(__name__)
_TRACE_FILE = Path(__file__).resolve().parent / 'haier_debug.log'


def _trace_debug(message: str) -> None:
    try:
        _TRACE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with _TRACE_FILE.open('a', encoding='utf-8') as f:
            f.write(message + '\n')
    except Exception:
        _LOGGER.exception('trace debug write failed')


class HaierAbstractEntity(Entity, ABC):

    _device: HaierDevice

    _attribute: HaierAttribute

    def __init__(self, device: HaierDevice, attribute: HaierAttribute):
        self._attr_unique_id = '{}.{}_{}'.format(DOMAIN, device.id, attribute.key).lower()
        self.entity_id = self._attr_unique_id
        self._attr_should_poll = False

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.id.lower())},
            name=device.name,
            manufacturer='娴峰皵',
            model=device.product_name
        )

        self._attr_name = attribute.display_name
        for key, value in attribute.options.items():
            setattr(self, '_attr_' + key, value)

        self._device = device
        self._attribute = attribute
        self._attr_available = False
        self._attributes_data = {}

    def _send_command(self, attributes):
        """
        Send a control command.
        """
        _trace_debug('entity_send_command {} {}'.format(self._attr_unique_id, attributes))
        fire_event(self.hass, EVENT_DEVICE_CONTROL, {
            'deviceId': self._device.id,
            'attributes': attributes
        })

    @abstractmethod
    def _update_value(self):
        pass

    async def async_added_to_hass(self) -> None:
        def gateway_disconnected_callback(event):
            self._attr_available = False
            self.schedule_update_ha_state()

        self.async_on_remove(listen_event(self.hass, EVENT_GATEWAY_DISCONNECTED, gateway_disconnected_callback))

        def data_callback(event):
            if event.data['deviceId'] != self._device.id:
                return

            self._attr_available = True
            self._attributes_data = event.data['attributes']
            self._update_value()
            self.schedule_update_ha_state()

        self.async_on_remove(listen_event(self.hass, EVENT_DEVICE_DATA_CHANGED, data_callback))

        def device_online_callback(event):
            if event.data['deviceId'] != self._device.id:
                return

            self._attr_available = event.data['online']
            self.schedule_update_ha_state()

        self.async_on_remove(listen_event(self.hass, EVENT_DEVICE_ONLINE_CHANGED, device_online_callback))

"""Config flow for Entity Fallback."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.components.tts import Voice
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_component import DATA_INSTANCES
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    ObjectSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_COOLDOWN,
    CONF_ENGINES,
    CONF_KIND,
    CONF_LANGUAGE,
    CONF_OPTIONS,
    CONF_OVERRIDES,
    CONF_PASS_ON_EMPTY,
    CONF_TIMEOUT,
    DEFAULT_COOLDOWN,
    DOMAIN,
    KINDS,
)

CONF_NAME = "name"
# Chain form: whether to go on to one form per engine.
CONF_PER_ENGINE = "per_engine"
# Engine form. Voice and the other options are stored together as the
# engine's options.
CONF_VOICE = "voice"
CONF_OTHER_OPTIONS = "other_options"


def _seconds(maximum: float) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=0.5,
            max=maximum,
            step=0.5,
            unit_of_measurement="s",
            mode=NumberSelectorMode.BOX,
        )
    )


def _choice(options: list[SelectOptionDict]) -> SelectSelector:
    """Return a dropdown that also accepts a value that is not listed."""
    return SelectSelector(
        SelectSelectorConfig(
            options=options, custom_value=True, mode=SelectSelectorMode.DROPDOWN
        )
    )


def _schema(kind: str, current: dict[str, Any], with_name: bool) -> probatio.Schema:
    """Return the form of a chain, filled with its current settings."""
    fields: dict[Any, Any] = {}
    if with_name:
        fields[probatio.Required(CONF_NAME, default=f"{kind.upper()} fallback")] = (
            TextSelector()
        )
    fields.update(
        {
            probatio.Required(
                CONF_ENGINES, default=current.get(CONF_ENGINES, [])
            ): EntitySelector(
                EntitySelectorConfig(domain=kind, multiple=True, reorder=True)
            ),
            probatio.Required(
                CONF_TIMEOUT, default=current.get(CONF_TIMEOUT, KINDS[kind].timeout)
            ): _seconds(120),
            probatio.Required(
                CONF_COOLDOWN, default=current.get(CONF_COOLDOWN, DEFAULT_COOLDOWN)
            ): _seconds(86400),
            probatio.Required(CONF_PER_ENGINE, default=False): BooleanSelector(),
        }
    )
    return probatio.Schema(fields)


def _validate(
    hass: HomeAssistant, user_input: dict[str, Any], current: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Return the cleaned settings of a chain and any form errors.

    The per-engine settings of the engines that stay in the chain are kept.
    """
    errors: dict[str, str] = {}
    engines: list[str] = user_input.get(CONF_ENGINES) or []
    registry = er.async_get(hass)

    if not engines:
        errors[CONF_ENGINES] = "no_engines"
    elif len(set(engines)) != len(engines):
        errors[CONF_ENGINES] = "duplicate_engines"
    elif any(
        (entry := registry.async_get(entity_id)) and entry.platform == DOMAIN
        for entity_id in engines
    ):
        # A chain inside a chain could end up calling itself.
        errors[CONF_ENGINES] = "nested_fallback"

    overrides: dict[str, Any] = current.get(CONF_OVERRIDES) or {}
    return (
        {
            CONF_ENGINES: engines,
            CONF_TIMEOUT: user_input[CONF_TIMEOUT],
            CONF_COOLDOWN: user_input[CONF_COOLDOWN],
            CONF_OVERRIDES: {
                entity_id: override
                for entity_id, override in overrides.items()
                if entity_id in engines
            },
        },
        errors,
    )


def _live_entity(hass: HomeAssistant, kind: str, entity_id: str) -> Entity | None:
    """Return the engine's entity, if it exists right now."""
    if component := hass.data.get(DATA_INSTANCES, {}).get(kind):
        return component.get_entity(entity_id)
    return None


def _engine_schema(
    hass: HomeAssistant, kind: str, entity_id: str, override: dict[str, Any]
) -> probatio.Schema:
    """Return the form of one engine.

    Languages and voices are offered from what the engine reports. Both also
    accept free text, because an engine that is off reports nothing.
    """
    entity = _live_entity(hass, kind, entity_id)
    # A conversation agent may answer "*": any language.
    supported = getattr(entity, "supported_languages", None)
    languages: list[str] = sorted(supported) if isinstance(supported, list) else []
    fields: dict[Any, Any] = {
        probatio.Optional(CONF_LANGUAGE): _choice(
            [SelectOptionDict(value=code, label=code) for code in languages]
        )
    }
    if kind == "tts":
        voices: list[Voice] = []
        if entity is not None:
            language = override.get(CONF_LANGUAGE) or getattr(
                entity, "default_language", None
            )
            if language:
                voices = entity.async_get_supported_voices(language) or []  # type: ignore[attr-defined]
        fields[probatio.Optional(CONF_VOICE)] = _choice(
            [SelectOptionDict(value=v.voice_id, label=v.name) for v in voices]
        )
    fields[probatio.Optional(CONF_TIMEOUT)] = _seconds(120)
    if kind == "stt":
        fields[probatio.Optional(CONF_PASS_ON_EMPTY)] = BooleanSelector()
    if kind == "tts":
        fields[probatio.Optional(CONF_OTHER_OPTIONS)] = ObjectSelector()
    return probatio.Schema(fields)


def _engine_form_values(override: dict[str, Any]) -> dict[str, Any]:
    """Return an engine's stored settings as its form shows them."""
    options = dict(override.get(CONF_OPTIONS) or {})
    values: dict[str, Any] = {}
    if language := override.get(CONF_LANGUAGE):
        values[CONF_LANGUAGE] = language
    if voice := options.pop(CONF_VOICE, None):
        values[CONF_VOICE] = voice
    if (timeout := override.get(CONF_TIMEOUT)) is not None:
        values[CONF_TIMEOUT] = timeout
    if options:
        values[CONF_OTHER_OPTIONS] = options
    if override.get(CONF_PASS_ON_EMPTY):
        values[CONF_PASS_ON_EMPTY] = True
    return values


def _engine_override(
    user_input: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Return an engine's settings as stored, and any form errors."""
    errors: dict[str, str] = {}
    override: dict[str, Any] = {}
    if language := user_input.get(CONF_LANGUAGE):
        override[CONF_LANGUAGE] = language
    other = user_input.get(CONF_OTHER_OPTIONS) or {}
    if not isinstance(other, dict):
        errors[CONF_OTHER_OPTIONS] = "invalid_options"
        other = {}
    options = dict(other)
    if voice := user_input.get(CONF_VOICE):
        options[CONF_VOICE] = voice
    if options:
        override[CONF_OPTIONS] = options
    if (timeout := user_input.get(CONF_TIMEOUT)) is not None:
        override[CONF_TIMEOUT] = float(timeout)
    if user_input.get(CONF_PASS_ON_EMPTY):
        override[CONF_PASS_ON_EMPTY] = True
    return override, errors


class _ChainFlow:
    """The steps shared by creating a chain and changing one.

    After the chain's own form comes, if asked for, one form per engine.
    """

    hass: HomeAssistant
    _kind: str
    _settings: dict[str, Any]
    _pending: list[str]

    def _async_finish(self) -> ConfigFlowResult:
        raise NotImplementedError

    async def _async_after_chain(
        self, kind: str, settings: dict[str, Any], per_engine: bool
    ) -> ConfigFlowResult:
        self._kind = kind
        self._settings = settings
        self._pending = list(settings[CONF_ENGINES]) if per_engine else []
        return await self.async_step_engine()

    async def async_step_engine(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the language, voice, timeout and the like of the next engine."""
        errors: dict[str, str] = {}
        overrides: dict[str, Any] = self._settings[CONF_OVERRIDES]
        if user_input is not None:
            override, errors = _engine_override(user_input)
            if not errors:
                entity_id = self._pending.pop(0)
                if override:
                    overrides[entity_id] = override
                else:
                    overrides.pop(entity_id, None)
                user_input = None
        if not self._pending:
            return self._async_finish()

        entity_id = self._pending[0]
        engines: list[str] = self._settings[CONF_ENGINES]
        state = self.hass.states.get(entity_id)
        override = overrides.get(entity_id) or {}
        return self.async_show_form(  # type: ignore[attr-defined, no-any-return]
            step_id="engine",
            data_schema=self.add_suggested_values_to_schema(  # type: ignore[attr-defined]
                _engine_schema(self.hass, self._kind, entity_id, override),
                user_input or _engine_form_values(override),
            ),
            errors=errors,
            description_placeholders={
                "engine": state.name if state else entity_id,
                "entity_id": entity_id,
                "position": str(engines.index(entity_id) + 1),
                "total": str(len(engines)),
            },
        )


class EntityFallbackConfigFlow(_ChainFlow, ConfigFlow, domain=DOMAIN):
    """Create a failover chain."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask which kind of engine the chain is for."""
        return self.async_show_menu(step_id="user", menu_options=list(KINDS))

    async def _async_step_chain(
        self, kind: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            settings, errors = _validate(self.hass, user_input, {})
            if not errors:
                self._name = user_input[CONF_NAME]
                return await self._async_after_chain(
                    kind, settings, user_input[CONF_PER_ENGINE]
                )
        return self.async_show_form(
            step_id=kind,
            data_schema=self.add_suggested_values_to_schema(
                _schema(kind, {}, with_name=True), user_input or {}
            ),
            errors=errors,
        )

    def _async_finish(self) -> ConfigFlowResult:
        return self.async_create_entry(
            title=self._name, data={CONF_KIND: self._kind}, options=self._settings
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return EntityFallbackOptionsFlow()


def _add_kind_step(kind: str) -> None:
    """Give the config flow the step that the menu opens for a kind."""

    async def step(
        self: EntityFallbackConfigFlow, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._async_step_chain(kind, user_input)

    step.__doc__ = f"Configure a {kind} chain."
    setattr(EntityFallbackConfigFlow, f"async_step_{kind}", step)


for _kind in KINDS:
    _add_kind_step(_kind)


class EntityFallbackOptionsFlow(_ChainFlow, OptionsFlow):
    """Change a failover chain."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the chain."""
        errors: dict[str, str] = {}
        if user_input is not None:
            settings, errors = _validate(
                self.hass, user_input, dict(self.config_entry.options)
            )
            if not errors:
                return await self._async_after_chain(
                    self.config_entry.data[CONF_KIND],
                    settings,
                    user_input[CONF_PER_ENGINE],
                )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _schema(
                    self.config_entry.data[CONF_KIND],
                    dict(self.config_entry.options),
                    with_name=False,
                ),
                user_input or {},
            ),
            errors=errors,
        )

    def _async_finish(self) -> ConfigFlowResult:
        return self.async_create_entry(data=self._settings)

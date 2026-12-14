"""Compile once and supply confirmed historical bars in a single event order."""

from packages.contracts.optional_symbols import has_symbol_option
from packages.compiler.compile import compile_source
from packages.compiler.frontend.parser import Source, language_version
from packages.compiler.semantic.binder import Catalog
from packages.compiler.semantic.specification import ROOT, SpecError, require_python, value_sha
from packages.compiler.semantic.snapshot_cache import load_snapshot
from packages.contracts import BarFrame, Diagnostic, HISTORICAL_PROFILE_ID, LITERAL_PROFILE_ID, OpenPineError, ValueType
from packages.marketdata import data_identity
from packages.runtime.engine import Runtime
from packages.runtime.operations import KERNELS
from packages.runtime.series import supported_rules
from packages.runtime.language import language_policy
from packages.runtime.history import series_policy
from packages.runtime.functions import function_policy
from packages.contracts.loops import loop_policy
from packages.contracts.arrays import array_policy
from packages.execution.identity import implementation_hash
from packages.execution.driver import HistoricalDriver,MemorySource

PROFILE_ID = LITERAL_PROFILE_ID


class Session:
    def __init__(self, snapshot=None, *, profile_id=PROFILE_ID,trade_history_factory=None,memory_mb=512):
        require_python()
        if profile_id not in (PROFILE_ID, HISTORICAL_PROFILE_ID):
            raise ValueError("Unknown implementation profile")
        self.profile_id = profile_id
        self.observer=None
        self.trade_history_factory=trade_history_factory
        if type(memory_mb) is not int or memory_mb<1:raise ValueError('Invalid worker memory budget.')
        self.memory_mb=memory_mb
        self.snapshot = snapshot if snapshot is not None else load_snapshot()
        self.capabilities = {name: (kernel.parameters, *kernel.aliases) for name, kernel in KERNELS.items()
                             if profile_id == HISTORICAL_PROFILE_ID or "updates_state" not in kernel.effects}
        self.catalogs = {}
        self.catalog = self.catalog_for(6)  # Compatibility accessor for callers inspecting the original slice.
        self.implementation_sha256 = implementation_hash()

    def catalog_for(self, version):
        if version in self.catalogs:
            return self.catalogs[version]
        if not self.snapshot.series or self.snapshot.series["versions"][str(version)]["policy"] != series_policy(version):
            raise SpecError("IMPLEMENTATION_MISSING", "Series policy is not implemented by this runtime")
        if not self.snapshot.functions or self.snapshot.functions["versions"][str(version)]["policy"] != function_policy(version):
            raise SpecError("IMPLEMENTATION_MISSING", "Function policy is not implemented by this runtime")
        if not self.snapshot.loops or self.snapshot.loops['versions'][str(version)]['policy'] != loop_policy(version):
            raise SpecError('IMPLEMENTATION_MISSING', 'Loop policy is not implemented by this runtime')
        if not self.snapshot.arrays or self.snapshot.arrays['versions'][str(version)]['policy'] != array_policy(version):
            raise SpecError('IMPLEMENTATION_MISSING','Array policy is not implemented by this runtime')
        # Reject unsupported core semantics before checking additive profiles
        # against the lock, preserving the original policy failure diagnostic.
        catalog = Catalog(self.snapshot, self.capabilities,
            {slot: slot for slot in ("open", "high", "low", "close", "volume", "bar_index")} if self.profile_id == HISTORICAL_PROFILE_ID else {}, version)
        if catalog.policy != language_policy(version):
            raise SpecError("IMPLEMENTATION_MISSING", "Statement policy is not implemented by this runtime")
        if self.profile_id == HISTORICAL_PROFILE_ID:
            rules = {row["rule_id"]: row for row in self.snapshot.registry_for(version)["rules"]}
            for rule_id, supported in supported_rules(version).items():
                if rule_id not in rules:
                    raise SpecError("SPEC_UNRESOLVED", f"Required runtime rule is missing: {rule_id}")
                admitted = self.snapshot.resolve(rules[rule_id]["semantic_assertion"], version)
                if admitted != supported:
                    raise SpecError("IMPLEMENTATION_MISSING", f"Kernel does not implement the admitted rule: {rule_id}")
            if catalog.references["close"].value_type != ValueType("float", "series"):
                raise SpecError("IMPLEMENTATION_MISSING", "Unsupported close value contract")
        self.catalogs[version] = catalog
        return catalog

    def compile(self, source: str, source_name: str = "<source>", *, libraries=None):
        version = language_version(Source(source, source_name), self.snapshot.grammar["directive_pattern"])
        return compile_source(source, source_name, self.catalog_for(version), self.implementation_sha256, self.profile_id,
                              libraries=libraries)

    def run(self, source: str, source_name: str = "<source>", *, data=None,primary_context=None,context_sources=(),broker_settings=None,inputs=None,magnifier=None,lower_data=None,execution_time_ms=None,visible_range=None,corporate_actions=None,fx_rates=None,libraries=None):
        program = self.compile(source, source_name, libraries=libraries)
        return program, self.execute(program, data=data,primary_context=primary_context,context_sources=context_sources,broker_settings=broker_settings,inputs=inputs,magnifier=magnifier,lower_data=lower_data,execution_time_ms=execution_time_ms,visible_range=visible_range,corporate_actions=corporate_actions,fx_rates=fx_rates)

    def validate_program(self, program):
        identity = program.identity
        version = identity.language_version
        if type(version) is not int or version not in range(1, 7):
            raise OpenPineError(Diagnostic("ARTIFACT_INCOMPATIBLE", "ARTIFACT_VERSION", "Invalid Pine version."))
        semantic_profile, semantic_hash, notes = self.snapshot.semantic_identity(version)
        expected = (self.snapshot.lock["manifest_sha256"], value_sha(self.snapshot.lock), semantic_hash,
                    semantic_profile, self.profile_id, self.implementation_sha256, notes)
        actual = (identity.spec_manifest_sha256, identity.spec_lock_sha256, identity.semantic_sha256,
                  identity.semantic_profile_id, identity.implementation_profile_id, identity.implementation_sha256,
                  identity.compatibility_notes)
        if actual != expected or len(identity.source_sha256) != 64 or any(c not in "0123456789abcdef" for c in identity.source_sha256):
            raise OpenPineError(Diagnostic("ARTIFACT_INCOMPATIBLE", "ARTIFACT_IDENTITY", "Artifact specification, profile or implementation differs from this installation."))
        catalog = self.catalog_for(version)
        from packages.runtime.history_memory import HistoryAccount
        from packages.contracts.memory import job_memory
        runtime = Runtime(identity, catalog.contracts.values(), (*catalog.references.values(), *catalog.legacy_references),
                          history_account=HistoryAccount(job_memory(self.memory_mb)['state_and_restore_bytes']))
        runtime.admit(program)
        runtime.observer=self.observer
        return runtime

    def execute(self, program, *, data=None, progress=None, cancelled=None,primary_context=None,context_sources=(),broker_settings=None,inputs=None,magnifier=None,lower_data=None,execution_time_ms=None,visible_range=None,corporate_actions=None,fx_rates=None):
        runtime = self.validate_program(program)
        from packages.contracts.inputs import settings_for
        from packages.execution.linked_inputs import resolve_inputs
        inputs, linked_plots = resolve_inputs(program, inputs, data)
        settings=settings_for(program,inputs)
        version = program.identity.language_version
        if self.profile_id == PROFILE_ID:
            if data is not None or execution_time_ms is not None or visible_range is not None:
                raise OpenPineError(Diagnostic("PROFILE_UNCOVERED", "BAR_PROFILE", "Select the historical profile for bar input.", language_version=version))
            return runtime.run(program,settings=settings)
        if data is None:
            raise OpenPineError(Diagnostic("INPUT_UNAVAILABLE", "BARS_REQUIRED", "Historical execution requires --bars input.", language_version=version))
        identity = data_identity(data)
        source=MemorySource(data)
        contexts=self.context_scheduler(program,runtime,source,primary_context,context_sources,settings=settings,
                                        execution_time_ms=execution_time_ms)
        from packages.execution.environment import source_policy
        driver=HistoricalDriver(runtime.prepare(program,settings=settings),source,contexts,source_policy(program,source,broker_settings,inputs=settings),trade_history_factory=self.trade_history_factory,magnifier=magnifier,lower_source=MemorySource(lower_data) if lower_data is not None else None,execution_time_ms=execution_time_ms,visible_range=visible_range,corporate_actions=corporate_actions,fx_rates=fx_rates)
        driver.evaluation.linked_plots = linked_plots
        try:
            driver.run(progress=progress,cancelled=cancelled)
            return driver.finish(identity)
        finally:
            if driver.simulation is not None:driver.simulation.close()

    def execute_stream(self, program, source, sink, *, progress=None, cancelled=None, execution_time_ms=None, visible_range=None,corporate_actions=None,fx_rates=None):
        if self.profile_id != HISTORICAL_PROFILE_ID:
            raise OpenPineError(Diagnostic("PROFILE_UNCOVERED", "BAR_PROFILE", "Streaming requires historical profile."))
        driver=self.stream_driver(program,source,sink,execution_time_ms=execution_time_ms,visible_range=visible_range,corporate_actions=corporate_actions,fx_rates=fx_rates)
        driver.run(progress=progress,cancelled=cancelled)
        return driver.finish_stream(source.identity)

    def stream_driver(self,program,source,sink,*,primary_context=None,context_sources=(),simulation_policy=None,settings=None,evaluation_window=None,magnifier=None,lower_source=None,execution_time_ms=None,visible_range=None,corporate_actions=None,fx_rates=None):
        runtime=self.validate_program(program)
        from packages.contracts.inputs import admitted_settings
        settings=admitted_settings(program,settings)
        contexts=self.context_scheduler(program,runtime,source,primary_context,context_sources,settings=settings,
                                        execution_time_ms=execution_time_ms)
        from packages.execution.environment import source_policy
        policy=source_policy(program,source,simulation_policy.settings if simulation_policy else None,inputs=settings)
        if simulation_policy is not None and policy!=simulation_policy:raise ValueError('Compiled strategy differs from the pinned broker policy.')
        return HistoricalDriver(runtime.prepare(program,output_sink=sink,settings=settings),source,contexts,policy,evaluation_window,trade_history_factory=self.trade_history_factory,magnifier=magnifier,lower_source=lower_source,execution_time_ms=execution_time_ms,visible_range=visible_range,corporate_actions=corporate_actions,fx_rates=fx_rates)

    def context_scheduler(self,program,runtime,source,primary,context_sources,*,settings=None,execution_time_ms=None):
        from packages.contracts.context_ir import request_nodes
        from packages.contracts.footprint import requests as footprint_requests
        footprint = footprint_requests(program)
        if primary is None and not context_sources and not request_nodes(program) and not footprint:return None
        if hasattr(source,"bind_identity"):source.bind_identity()
        if primary is None:
            from packages.contracts.primary_targets import uses_primary
            if footprint or uses_primary(program) or any(has_symbol_option(n) for n in request_nodes(program)):
                from packages.contracts.contexts import MarketContext
                primary=MarketContext(source.identity.context_id,source.identity.symbol,source.identity.timeframe,
                    getattr(source,'manifest',{}).get('provenance',{}).get('provider','in-memory.1'))
        from packages.contracts.primary_targets import uses_primary
        if uses_primary(program):
            from packages.contracts.prepared_requests import graph
            graph(program,settings,primary=primary)
        from packages.execution.contexts import ContextScheduler
        return ContextScheduler(program,runtime,primary,source,context_sources,settings=settings,
                                execution_time_ms=execution_time_ms)

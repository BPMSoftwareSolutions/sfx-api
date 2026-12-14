"""A resident Python kernel session with fixture declaration reads."""
import copy
import json
from pathlib import Path
import sys

root, rows_file, authority = map(Path, sys.argv[1:])
sys.path[:0] = [str(root / 'languages/python/src'), str(root / 'languages/python/site-packages')]
from scenario_kernel.kernel.bootstrap.data_access import create_data_access
from scenario_kernel.kernel.bootstrap.declared_read_port import resolve_declared_read_port
from scenario_kernel.kernel.bootstrap.database_read_session import ReadSessionEvidence
from scenario_kernel.kernel.bootstrap.entry import run_resident_envelopes
from scenario_kernel.kernel.bootstrap.observation_channel import ObservationSinks
from scenario_kernel.kernel.bootstrap.invocation_boot import invoke_declared_capability_in_session
from scenario_kernel.kernel.bootstrap.runtime_configuration import read_kernel_boot_configuration
from dataclasses import replace

fixture = json.loads(rows_file.read_bytes())
declared_read = resolve_declared_read_port(replace(read_kernel_boot_configuration(),
    sda_root=root, provider_authority_path=authority))


class Session:
    authority = fixture['ground']
    declarations = None

    def __init__(self):
        self.reads = []

    def __call__(self, statement, options=None):
        rows = fixture['reads'][statement]
        key = ((options or {}).get('input') or {}).get('capabilityId', '')
        self.reads.append(statement + ':' + key)
        return copy.deepcopy(rows[key] if key in rows else rows[''])

    def resolve_revision(self, requested):
        """As resident_session.py does, before the delivery has a declaration cache: what it reads, every delivery reads."""
        self.reads.clear()
        create_data_access(query=self, authority=self.authority, declared_read=declared_read).read(
            declared_read.revision_read_id, {} if requested is None else {'authorityRevision': requested}, None)
        if self.reads:
            raise RuntimeError('CATALOG_REVISION_READ_THE_ESTATE:' + ','.join(self.reads))

    def run_envelope(self, envelope, *, execute):
        self.resolve_revision(envelope['request'].get('authorityRevision'))
        return invoke_declared_capability_in_session(request=envelope['request'], read_query=self,
            data_access=create_data_access(query=self, authority=self.authority, declared_read=declared_read),
            session_evidence=ReadSessionEvidence(),
            sda_root=root, provider_authority_path=authority)

    def close(self):
        pass


def emit(value):
    print('SFX_OBSERVATION', json.dumps(value), file=sys.stderr, flush=True)
    return True


sys.exit(run_resident_envelopes(boot_configuration=None, timeout_ms=30000, stdin=sys.stdin,
    stdout=sys.stdout, session_factory=Session, sda_root=root, observation_channel=ObservationSinks(emit, emit)))

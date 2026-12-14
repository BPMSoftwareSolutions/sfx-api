// SDA's resident protocol and graph runner with fixture declaration reads.
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';

const [root, rowsFile, providerAuthorityPath] = process.argv.slice(2);
const boot = name => import(pathToFileURL(root + '/languages/typescript/src/kernel/bootstrap/' + name));
const {primeDataAccessAuthority} = await boot('data-access.mjs');
const {resolveDeclaredReadPort, withDeclaredReadProvider} = await boot('declared-read-port.mjs');
const {invokeDeclaredCapabilityInSession} = await boot('invocation-boot.mjs');
const {runResidentDelivery} = await boot('resident-delivery.mjs');
const fixture = JSON.parse(fs.readFileSync(rowsFile));
const provider = await resolveDeclaredReadPort({sdaRoot: root, providerAuthorityPath});
const openQuery = reads => {
    const query = async (statement, options) => {
        const rows = fixture.reads[statement];
        const answer = rows?.[options?.input?.capabilityId] ?? rows?.[''];
        if (!answer) throw Error('Missing fixture read ' + statement);
        reads.push(statement + ':' + (options?.input?.capabilityId ?? ''));
        return structuredClone(answer);
    };
    primeDataAccessAuthority(query, fixture.ground);
    return query;
};
process.exitCode = await runResidentDelivery({
    stdin: process.stdin, stdout: process.stdout, sdaRoot: root, timeoutMs: 30000,
    observation: {channel: {record: value => { process.stderr.write('SFX_OBSERVATION ' + JSON.stringify(value) + '\n'); return true; },
                            frame: value => process.stderr.write('SFX_OBSERVATION ' + JSON.stringify(value) + '\n')}},
    openSession: () => ({close: async () => {}}),
    executeEnvelope: async (envelope, delivery) => {
        const reads = [], readQuery = openQuery(reads);
        const invoke = withDeclaredReadProvider(provider, query => invokeDeclaredCapabilityInSession({
            request: envelope.request, sdaRoot: root, credentialVault: {locatorBindings: {}},
            readQuery: query, sessionEvidence: {sessionId: 'local'}, onObservation: delivery.observe, bootConfiguration: {providerAuthorityPath}
        }), envelope.request?.authorityRevision);
        // As resident-read-session.mjs does, before the delivery has a declaration cache: what it reads, every delivery reads.
        await invoke.resolveRevision(readQuery);
        if (reads.length > 0) throw Error('CATALOG_REVISION_READ_THE_ESTATE:' + reads.join(','));
        return invoke(readQuery);
    }
});

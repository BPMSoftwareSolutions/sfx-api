// SDA's resident protocol and graph runner with fixture declaration reads.
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';

const [root, rowsFile, providerAuthorityPath] = process.argv.slice(2);
const boot = name => import(pathToFileURL(root + '/languages/typescript/src/kernel/bootstrap/' + name));
const {primeDataAccessAuthority} = await boot('data-access.mjs');
const {bindDeclaredReadProvider, resolveDeclaredReadPort} = await boot('declared-read-port.mjs');
const {invokeDeclaredCapabilityInSession} = await boot('invocation-boot.mjs');
const {runResidentDelivery} = await boot('resident-delivery.mjs');
const fixture = JSON.parse(fs.readFileSync(rowsFile));
const query = async (statement, options) => {
    const rows = fixture.reads[statement];
    const answer = rows?.[options?.input?.capabilityId] ?? rows?.[''];
    if (!answer) throw Error('Missing fixture read ' + statement);
    return structuredClone(answer);
};
primeDataAccessAuthority(query, fixture.ground);
bindDeclaredReadProvider(query, await resolveDeclaredReadPort({sdaRoot: root, providerAuthorityPath}));
process.exitCode = await runResidentDelivery({
    stdin: process.stdin, stdout: process.stdout, sdaRoot: root, timeoutMs: 30000,
    observation: {channel: {record: value => { process.stderr.write('SFX_OBSERVATION ' + JSON.stringify(value) + '\n'); return true; },
                            frame: value => process.stderr.write('SFX_OBSERVATION ' + JSON.stringify(value) + '\n')}},
    openSession: () => ({close: async () => {}}),
    executeEnvelope: (envelope, delivery) => invokeDeclaredCapabilityInSession({
        request: envelope.request, sdaRoot: root, credentialVault: {locatorBindings: {}},
        readQuery: query, sessionEvidence: {sessionId: 'local'}, onObservation: delivery.observe, bootConfiguration: {providerAuthorityPath}
    })
});

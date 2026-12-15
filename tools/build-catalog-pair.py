"""Build the optional catalogue command that groups two checks in one candidate delivery."""
import base64
import hashlib
import json
from pathlib import Path

from catalog_declarations import (FIXTURE, INDEPENDENT, INVOKE, NAMESPACE, PAIR, PAIR_RESULT, Graph,
                                  arr, both, either, eq, every, fixture_request, includes, is_kind, length,
                                  first, let, lit, obj, ref, same, text, when)


ROOT = Path(__file__).resolve().parents[1]


def branches(g, request, mode):
    select = mode == 'select'
    launch = PAIR + '-' + mode
    end = launch + '-join'
    join = mode + '-collect'
    if select:
        # Reuse the complete frozen selector binding. Never infer a language
        # from the manifest, a prior selection or the fixture's expected value.
        path = ROOT / 'authorities/host-bundle/capabilities/select-api-run-language.json'
        source = json.loads(path.read_bytes())['graphSource']
        [binding] = [p for p in source['interfaceAuthority']['portBindings']
                     if p['platformCapabilityId'] == 'sfx-api-run-language-port.v1']
    g.scenario(launch, request, request, [g.sej(launch, 'send', obj(items=ref('items')))], False)
    calls, joins, answers = [], [], []
    for index, slot in enumerate(['left', 'right']):
        leg = launch + '-' + slot
        step = 'items.' + str(index) + '.'
        if select:
            operations = [
                g.sej(leg, 'request', obj(capabilityId=ref(step + 'dispatchRequest.capabilityId'),
                                          namespaceId=lit(NAMESPACE))),
                g.port(leg, 'call', binding['platformCapabilityId'], binding['configuration'])
            ]
        else:
            operations = [
                g.sej(leg, 'request', fixture_request(ref(step + 'executionTarget'), ref(step + 'dispatchRequest'))),
                g.port(leg, 'call', 'generic-capability-invocation.v1', dict(INVOKE))
            ]
        g.scenario(leg, request, request, operations, False)
        g.transition(launch, leg, request, 'broadcast')
        g.transitions[-1]['edgeGroupId'] = mode
        calls.append('edge:' + g.transitions[-1]['transitionId'])
        for kind in ('join', 'failure', 'cancellation'):
            g.transition(leg, end, request, kind)
            g.transitions[-1].update(edgeGroupId=join, joinSlotId=slot)
            if kind == 'join':
                joins.append('edge:' + g.transitions[-1]['transitionId'])
        # Join by slot name on both ordered and keyed settlement carriers.
        result = ref('', 'payload') if select else ref('result', 'payload')
        answers.append(let(
            when(both(eq(ref('disposition', 'settled'), lit('completed')),
                      lit(True) if select else eq(ref('disposition', 'payload'), lit('terminated')),
                      is_kind(result, 'object')),
                 obj(outcome=result), obj(failure=lit('HOST_CATALOG_PAIR_INCOMPLETE'))),
            row=when(is_kind(ref(), 'array'), first(ref(), 'row', eq(ref('slotId', 'row'), lit(slot))), lit(None)),
            settled=when(is_kind(ref(), 'array'), ref('settlement', 'row'), ref(slot)),
            payload=ref('outcomeEnvelope.payload', 'settled')))
    g.scenario(end, request, PAIR_RESULT, [
        g.sej(end, 'answer', obj(contractId=lit(PAIR_RESULT), answers=arr(*answers)))
    ], True)
    g.groups.extend([
        dict(groupId=mode, kind='broadcast', policy='all', edgeIds=calls,
             dispatchAuthorityId='checks.v1', completionJoinGroupId=join),
        dict(groupId=join, kind='join', policy='all-required', edgeIds=joins,
             joinCellId='cell:scenario:' + end, requiredSlotIds=['left', 'right'])
    ])


def build():
    request = PAIR + '-request.v1'
    g = Graph(PAIR, 'Check two independent commands under one candidate revision.', request, PAIR_RESULT)
    selector = 'select-api-run-language'
    # Only the read-only selection self-check may come through the ordinary
    # wrapper. A direct delivery must match its independently resolved pin.
    target = ref('executionTarget', 'item')
    selecting = eq(ref('mode'), lit('select'))
    approved = both(
        text(ref('facts.authorityRevision')),
        either(both(selecting, same(ref('facts.invocationChain'), lit([FIXTURE, PAIR]))),
               both(same(ref('facts.invocationChain'), lit([PAIR])),
                    eq(ref('candidateRevision'), ref('facts.authorityRevision')))),
        is_kind(ref('items'), 'array'), eq(length(ref('items')), lit(2)),
        every(ref('items'), 'item', both(
            is_kind(ref('dispatchRequest', 'item'), 'object'),
            either(both(selecting, eq(target, lit(selector)), text(ref('dispatchRequest.capabilityId', 'item'))),
                   both(eq(ref('mode'), lit('fixture')), includes(lit(list(INDEPENDENT)), target))))))
    g.scenario(PAIR, request, request, [
        g.port(PAIR, 'facts', 'sfx-api-delivery-facts-port.v1', {'resultPath': 'facts'}),
        g.sej(PAIR, 'check', when(approved, obj(variant=when(selecting, lit('SELECT'), lit('FIXTURE')),
                                              items=ref('items')), obj(variant=lit('DENY'))))
    ], False, ('SELECT', 'FIXTURE', 'DENY'))
    g.scenario(PAIR + '-deny', request, PAIR_RESULT, [
        g.sej(PAIR + '-deny', 'answer', obj(code=lit('HOST_CATALOG_PAIR_INVALID')))
    ], True)
    for mode in ['select', 'fixture', 'deny']:
        g.transition(PAIR, PAIR + '-' + mode, request, 'selection', mode.upper())
        g.transitions[-1]['edgeGroupId'] = 'gate'
    g.groups.append(dict(groupId='gate', kind='selection', policy='exactly-one', exhaustive=True, exclusive=True,
                         edgeIds=['edge:' + t['transitionId'] for t in g.transitions]))
    for mode in ['select', 'fixture']:
        branches(g, request, mode)
    doc = g.document(request)
    graph = doc['graphSource']
    graph.update(graphType='sda-semantic-execution-graph.v2',
                 requiredExecutionFeatures=['declared-concurrent-dispatch.v1'],
                 readyArbitration='causal-activation-order.v1', executionBudget={'maximumInFlightEffects': 2},
                 dispatchAuthorities=[dict(dispatchAuthorityId='checks.v1', mode='concurrent', legCount=2,
                                           maximumActiveBranches=2, maximumInFlightEffects=2,
                                           readyOrder='declared-edge-order', branchFailure='collect',
                                           ownership='join-before-return')])
    raw = json.dumps(graph, ensure_ascii=False, separators=(',', ':')).encode()
    doc['closure'][0]['scenario_definition_digest'] = base64.b64encode(hashlib.sha256(raw).digest()).decode()
    items = [dict(executionTarget=selector, executionNamespace=NAMESPACE, inputType='json',
                  dispatchRequest=dict(capabilityId=name, namespaceId=NAMESPACE)) for name in [FIXTURE, selector]]
    fixtures = [dict(input=dict(mode='select', items=items),
                     expected=dict(contractId=PAIR_RESULT, answers=[dict(outcome=dict(language='csharp', crossings=[]))] * 2))]
    return doc, fixtures


if __name__ == '__main__':
    folder = ROOT / 'catalog/maintenance' / PAIR
    folder.mkdir(exist_ok=True)
    for name, value in zip(['capability', 'fixtures'], build()):
        (folder / (name + '.json')).write_bytes((json.dumps(value, indent=1, ensure_ascii=False) + '\n').encode())

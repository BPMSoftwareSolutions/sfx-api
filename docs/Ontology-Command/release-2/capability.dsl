capability preview-ontology-concept-rename
intent: Preview a proposed ontology label change from the supplied values without modifying the estate.
outcome: ontology-rename-preview.v1 describes the proposed change
inquiry: Would the supplied concept label change?
input contract ontology-rename-preview-request.v1 {"type":"object","required":["conceptId","currentLabel","proposedLabel"],"properties":{"conceptId":{"type":"string"},"currentLabel":{"type":"string"},"proposedLabel":{"type":"string"}}}
output contract ontology-rename-preview.v1 {"type":"object","required":["contractId","conceptId","currentLabel","proposedLabel","status"],"properties":{"contractId":{"type":"string"},"conceptId":{"type":"string"},"currentLabel":{"type":"string"},"proposedLabel":{"type":"string"},"status":{"type":"string"},"wouldChange":{"type":"boolean"}}}
cli display outcome as json
scenario preview-ontology-concept-rename root terminal
given: the concept identity and the current and proposed labels
when: the proposed rename is previewed
then: the outcome describes the proposed label change
operation preview-ontology-concept-rename.preview kind invoke-port port preview-ontology-concept-rename-preview
platform bind preview-ontology-concept-rename-preview
platform: sda-authority-transformation-port.v1
config: {"expression":{"op":"object","fields":{"contractId":{"op":"literal","value":"ontology-rename-preview.v1"},"conceptId":{"op":"path","path":"conceptId"},"currentLabel":{"op":"path","path":"currentLabel"},"proposedLabel":{"op":"path","path":"proposedLabel"},"status":{"op":"if","when":{"op":"equals","left":{"op":"path","path":"currentLabel"},"right":{"op":"path","path":"proposedLabel"}},"then":{"op":"literal","value":"UNCHANGED"},"else":{"op":"literal","value":"RENAME_PROPOSED"}},"wouldChange":{"op":"if","when":{"op":"equals","left":{"op":"path","path":"currentLabel"},"right":{"op":"path","path":"proposedLabel"}},"then":{"op":"literal","value":false},"else":{"op":"literal","value":true}}}}}

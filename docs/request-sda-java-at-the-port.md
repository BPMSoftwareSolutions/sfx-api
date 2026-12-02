# Request to SDA: a Java kernel that serves the host's declared reads

Date: 2026-12-01. From: sfx-api. To: SDA.

Evidence:
- SDA source at `5d48c96`, read. The working tree was clean.
- A Java kernel installed from that checkout by SDA's own installer (`KernelInstall install`, Temurin 17.0.21.1,
  artifact `sha256:609d89f7f2e2c88600817f705a422f1bf33935111f5eb689dd3a601b8814341a`, `sourceState: clean`), laid
  out as `tools/stage-hosted-kernels.py` stages an install under `/opt/sfx/kernel/`, with `deploy/kernel-host.java.json`.
- sfx-api at `c499d4b` with the Java plumbing of 2026-12-01: `providers/host-provider-authority.java.json` derived by
  `tools/derive-language-authorities.py`, and the bundle projected with `java` added to the workers in
  `sfx-api.config.json`.
- Each kernel was driven through `host/serve.py`'s own `Kernel.deliver`, as the facade delivers to a resident kernel.

Status: answered by SDA `c7e5ccf` on 2026-12-01, in SDA's docs/request-java-at-the-declared-read-port.md:
- Item 1 is D13 amended. The binding may carry `runnerGraphSource`.
- Item 2 is the Java interpreter's `static <class>.<method>` and its supertype method resolution. Appendix B passes as
  written.

On 2026-12-01 the owner also widened the goal from bundle reads to parity with C#, through host providers (SDA
docs/request-java-host-provider-parity.md).

Wiring the answer showed one more SDA gap. Java's `SemanticExecutionGraphMechanicProvider` refused a null outcome
(`LEXICAL_BINDING_NOT_AVAILABLE_AT_CELL_ALTITUDE`) where C# and Node accept it as a declared value, so every Java read
at the port failed. sfx-api fixed it in SDA's working tree on 2026-12-02 to C#'s rule. SDA reviewed the fix and added
conformance/execution-graph/value-graph-cell-outcomes.v1.json, which all four kernels replay; it is not committed yet.

With the fix, a Java kernel laid out as the image holds it:
- answered `read-api-host-configuration` with settings the facade carries;
- ran `probe-hosted-execution-java`;
- answered bundle reads under the pin and refused a tampered document.

The two gaps as first reported follow.

## What the host needs

The host runs one resident kernel per language and routes each run to the language that holds all of its providers
(`select-api-run-language`, features/select-api-run-language.feature). SDA `5d48c96` makes Java an obligation language,
so the host is adding Java workers and a Java bridge. Java comes last in the host's preference, so a run goes to a Java
kernel only when no other language holds every provider it needs.

Every kernel the host starts admits the host's pinned bundle before the host listens: the host delivers
`read-api-host-configuration` to each one, and exits unless they all answer the same settings. Each kernel boots with
the host's provider authority. That authority binds `sda-kernel-declared-read-port.v1` to `answer-host-declared-read` in
the generic provider's configured form (D12, D13). It answers a read of a capability the bundle holds from the bundle
under its pin, through the declared provider `sfx-api-host-bundle-read`. It passes every other read to
`sda-kernel-built-in-read.v1`. The owner's directions: "providers are declared capabilities as well", and the host
writes no provider code in any runtime language (features/answer-host-declared-read.feature).

Java has no built-in read (D17, KV-001). On 2026-12-01 the owner chose to start Java with bundle reads only: a Java
kernel serves capabilities the host's bundle holds, and estate reads in Java come later. The two gaps below block even
that.

## Gap 1: a configured capability bound at Java's declared-read port has no reads

`RequestNamedCapabilityInvocationProvider.invokeConfiguredCapability`
(languages/java/src/main/java/scenario/kernel/platform/RequestNamedCapabilityInvocationProvider.java:82) first reads
`execution-delivery`, and then the declared graph runner, through the context's declared reads. Its own comment
(line 78) says: "Under D17 the context of a provider bound at the declared-read port carries no reads of its own, so
such a binding's first read is refused as unbound." D13 has the other kernels run the configured form "on the delivery's
data access without the port" (kernel/semantic-authority/execution/declared-read-port.semantic-authority.json:74). Java
has no such data access. DeclaredReadDeliveryConformanceSuite.java:40-52 marks every case that binds the configured
capability at the port as not applicable to Java.

Reproduced. A resident Java kernel booted with `providers/host-provider-authority.java.json` answers both of these:

| Delivery | Answer |
|---|---|
| `read-api-host-configuration` | `failed`, `DECLARED_READ_PORT_NOT_BOUND:execution-delivery` |
| `probe-hosted-execution-java` | `failed`, `DECLARED_READ_PORT_NOT_BOUND:execution-delivery` |

The port is bound. The same authority resolves a binding for it through `MechanicRegistry.resolvePlatformBinding` and
`DeclaredReadPort.resolve`. The refusal comes from the configured capability's own first read, inside the port. So every
read fails, including those of capabilities the bundle holds, and a Java kernel cannot pass the host's startup check.

A resident Java kernel also reads `reuse-generation` through the port before every envelope
(KernelEntry.java:646-671). That read fails the same way.

## Gap 2: a Java operation program cannot compute the bundle's pin

`sfx-api-host-bundle-read` (providers/sfx-api-host-bundle.dependency.json) reads a document, takes the base64 SHA-256 of
its bytes, keeps the document only under the digest the caller names, and decodes it as strict UTF-8. Its C#, Node and
Python programs use only their standard libraries. A Java program for it cannot run on the interpreter at `5d48c96`:

- **Method lookup.** `DeclaredProviderOperation.publicMethod` (DeclaredProviderOperation.java:339) looks up a method only
  on the value's runtime class, and only when that class is public. `MessageDigest.getInstance("SHA-256")` returns
  `MessageDigest$Delegate`, which is private, so `hasher.digest` fails with `DECLARED_PROVIDER_METHOD_MISSING:digest`
  (reproduced). The strict decoder has the same problem: `Charset.forName("UTF-8")` and `newDecoder()` return classes in
  packages `java.base` does not export.
- **Static methods.** A bare invocation calls a static method of the entry's own class only (line 192). In the JDK,
  Base64, `Charset.forName` and `ByteBuffer.wrap` are reachable only through static methods of other classes.

C# does not meet either limit. Its program reaches everything through public constructors, and .NET reflection invokes a
public method on a non-public type.

## Requested

1. **A self-contained configured capability bound at the declared-read port runs in Java without reads of its own.**
   The graph the host binds at the port, `answer-host-declared-read`, uses only `sda-authority-transformation-port.v1`
   and `sfx-api-host-bundle-read-port.v1`. Both are bound by the registry and the host's provider authority (D15). Two
   shapes the host can carry. The choice is SDA's.
   - **The kernel's own runner.** In Java, the configured form compiles and executes its graph source on the kernel's
     declared graph runner, realized from the registry and the host's provider authority alone. A port that needs a read
     is refused by name.
   - **A runner the binding carries.** The binding's configuration carries the runner's graph source and the delivery
     target beside the target graph source. The kernel still reads no document, and pinning them is the host's (D13).

   Conformance: a configured capability at the port that answers a read from a pinned document, with no session,
   replayed in Java.
2. **The Java operation interpreter reaches the JDK as the other interpreters reach their standard libraries.**
   - (a) A method of a value whose class is not accessible is resolved among the value's accessible public supertypes:
     public, and in an exported package.
   - (b) A program can call a public static method of a named class. Suggested form, after `new <Type>`:
     `static <binary class name>.<method>`.

   Conformance: the program in Appendix B, against a pinned document, a wrong pin, bytes that are not UTF-8 and a
   missing file.

A prototype of item 2 is in Appendix A, about 25 lines in `DeclaredProviderOperation.java`. With it, the program in
Appendix B answers `{carry, text}` for the host's manifest under its pin. A wrong pin is refused with
`DECLARED_PROVIDER_TARGET_MISSING:match`, bytes that are not UTF-8 with `MalformedInputException`, and a missing file
with `FileNotFoundException`, as the other three languages refuse them. Java's 14 declared-provider-operation cases
pass with it. `KernelConformanceSuite` gave identical per-area totals before and after the patch. That run was from a
class directory outside the SDA root, so 170 cases failed `SEJ_AUTHORITY_MISSING` both times. Those are not evidence
either way.

## What the host does once these land

This is host work, not SDA's.
- Add Appendix B to `providers/sfx-api-host-bundle.dependency.json` as its `java` program, under
  `"runtimes": {"java": {"package": "java.security.MessageDigest"}}`. `tools/derive-language-authorities.py` then
  declares it in the Java authority.
- Answer, in the Java authority's declared-read graph, the reads a Java delivery makes that the bundle does not hold
  today. These are `execution-delivery`, naming a runner the bundle holds, and `reuse-generation`, with `reuse_key` and
  `declaration_generation` from the bundle pin. Every other estate read is refused by name. Until a Java estate read
  exists, a Java kernel serves only capabilities the bundle holds.
- Add `java` to `workers.instances` and `bridges.instances` in `sfx-api.config.json`. Stage a linux-x64 Java install
  with `-JavaKernelRoot`, and give `tools/tests/local_language_cases.py` a Java session for the local acceptance run.

## What waits on it

Java workers and a Java bridge in the host, `probe-hosted-execution-java`, and run admission's routing to Java. Until
then the host runs no Java kernel. `select-api-run-language` refuses a capability whose providers are declared only for
Java with `PROVIDER_LANGUAGE_UNAVAILABLE`, before any run exists.

## Appendix A: prototype of item 2

```diff
--- a/languages/java/src/main/java/scenario/kernel/adapters/DeclaredProviderOperation.java
+++ b/languages/java/src/main/java/scenario/kernel/adapters/DeclaredProviderOperation.java
@@ -188,6 +188,13 @@
             Class<?> constructed = declaredName.equals(type.getSimpleName()) || declaredName.equals(type.getName())
                 ? type : loadSibling(type, declaredName);
             return construct(constructed, declaredName, arguments);
+        }
+        if (invocation.startsWith("static ")) {
+            String declared = invocation.substring(7).trim();
+            int split = declared.lastIndexOf('.');
+            if (split <= 0) throw new IllegalStateException("DECLARED_PROVIDER_INVOCATION_INVALID:" + invocation);
+            Class<?> owner = loadSibling(type, declared.substring(0, split));
+            return settle(invokeMethod(null, owner, declared.substring(split + 1), arguments), await);
         }
         if (!invocation.contains(".")) {
             return settle(invokeMethod(null, type, invocation, arguments), await);
@@ -337,13 +344,28 @@
     }
 
     private static Method publicMethod(Class<?> type, String name, List<Object> arguments) {
-        if (!Modifier.isPublic(type.getModifiers())) return null;
-        for (Method method : type.getMethods()) {
-            if (method.getName().equals(name) && bind(method.getParameterTypes(), arguments) != null) return method;
+        java.util.ArrayDeque<Class<?>> pending = new java.util.ArrayDeque<>(List.of(type));
+        Set<Class<?>> seen = new LinkedHashSet<>();
+        while (!pending.isEmpty()) {
+            Class<?> candidate = pending.removeFirst();
+            if (candidate == null || !seen.add(candidate)) continue;
+            if (accessible(candidate)) {
+                for (Method method : candidate.getMethods()) {
+                    if (method.getName().equals(name) && bind(method.getParameterTypes(), arguments) != null) return method;
+                }
+            }
+            if (candidate.getSuperclass() != null) pending.addLast(candidate.getSuperclass());
+            pending.addAll(List.of(candidate.getInterfaces()));
         }
         return null;
     }
 
+    private static boolean accessible(Class<?> type) {
+        return Modifier.isPublic(type.getModifiers())
+            && (type.getEnclosingClass() == null || accessible(type.getEnclosingClass()))
+            && type.getModule().isExported(type.getPackageName());
+    }
+
     private static Object call(Method method, Object target, Object[] arguments) throws Exception {
         try {
             return method.invoke(target, arguments);
```

## Appendix B: the Java program for `sfx-api-host-bundle` `read-document`

Its entry's class is `java.security.MessageDigest`, so `getInstance` is that class's static method. The parameters are
the dependency's own: `path`, `expected` (from `sha256Base64`) and `carry`. As in the Python program, a digest other than
`expected` leaves `match` empty, and the next step fails the read.

```json
[
  {"bind": "stream", "invocation": "new java.io.FileInputStream", "arguments": [{"op": "path", "from": "scope", "path": "path"}], "release": {"invocation": "stream.close"}},
  {"bind": "content", "invocation": "stream.readAllBytes"},
  {"bind": "hasher", "invocation": "getInstance", "arguments": [{"op": "literal", "value": "SHA-256"}]},
  {"bind": "digest", "invocation": "hasher.digest", "arguments": [{"op": "path", "from": "scope", "path": "content"}]},
  {"bind": "encoder", "invocation": "static java.util.Base64.getEncoder"},
  {"bind": "actual", "invocation": "encoder.encodeToString", "arguments": [{"op": "path", "from": "scope", "path": "digest"}]},
  {"bind": "pinned", "invocation": "new java.util.HashMap"},
  {"invocation": "pinned.put", "arguments": [{"op": "path", "from": "scope", "path": "expected"}, {"op": "literal", "value": "pinned"}]},
  {"bind": "match", "invocation": "pinned.$computed.$read", "selector": {"op": "path", "from": "scope", "path": "actual"}},
  {"bind": "matched", "invocation": "match.toUpperCase"},
  {"bind": "charset", "invocation": "static java.nio.charset.Charset.forName", "arguments": [{"op": "literal", "value": "UTF-8"}]},
  {"bind": "decoder", "invocation": "charset.newDecoder"},
  {"bind": "bytes", "invocation": "static java.nio.ByteBuffer.wrap", "arguments": [{"op": "path", "from": "scope", "path": "content"}]},
  {"bind": "chars", "invocation": "decoder.decode", "arguments": [{"op": "path", "from": "scope", "path": "bytes"}]},
  {"bind": "text", "invocation": "chars.toString"},
  {"bind": "value", "invocation": "new java.util.LinkedHashMap"},
  {"invocation": "value.put", "arguments": [{"op": "literal", "value": "carry"}, {"op": "path", "from": "scope", "path": "carry"}]},
  {"invocation": "value.put", "arguments": [{"op": "literal", "value": "text"}, {"op": "path", "from": "scope", "path": "text"}]}
]
```

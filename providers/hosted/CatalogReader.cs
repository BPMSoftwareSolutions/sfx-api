using System.Collections.Frozen;
using System.Net;
using System.Text.Json;

namespace Sfx.HostedProviders;

internal sealed record CatalogDocument(string Digest, long ObjectGeneration, string Text);
internal sealed record CatalogSnapshot(CatalogDocument Manifest, long Generation,
    FrozenDictionary<(string Namespace, string Capability), CatalogDocument> Capabilities);
internal sealed record CatalogSelection(CatalogSnapshot Snapshot, long PointerGeneration);

// Scope one reader to one configured store. Only verified immutable bytes survive a call.
// A delivery retains the returned snapshot even if the reader subsequently evicts it.
internal sealed class CatalogReader
{
    readonly TimeProvider clock;
    readonly TimeSpan refresh;
    readonly TimeSpan stale;
    readonly SemaphoreSlim gate = new(1);
    readonly Dictionary<string, CatalogDocument> documents = new(StringComparer.Ordinal);
    readonly Dictionary<string, CatalogSnapshot> snapshots = new(StringComparer.Ordinal);
    long? attempted;
    long? confirmed;
    CatalogSelection? active;
    Exception? failure;

    internal CatalogReader(TimeSpan refresh, TimeSpan stale, TimeProvider? clock = null)
    {
        if (refresh <= TimeSpan.Zero || stale < refresh)
            throw new ArgumentException("HOST_CATALOG_INTERVAL_INVALID");
        this.refresh = refresh;
        this.stale = stale;
        this.clock = clock ?? TimeProvider.System;
    }

    async Task<CatalogDocument> Read(CatalogObjects store, string digest, CancellationToken ct)
    {
        if (documents.TryGetValue(digest, out var cached)) return cached;
        var (bytes, generation) = await store.Document(digest, ct);
        var document = new CatalogDocument(digest, generation, System.Text.Encoding.UTF8.GetString(bytes));
        if (documents.Count >= 1024) documents.Remove(documents.Keys.First());
        documents.Add(digest, document);
        return document;
    }

    async Task<CatalogSnapshot> Load(CatalogObjects store, string digest, CancellationToken ct)
    {
        if (active?.Snapshot.Manifest.Digest == digest) return active.Snapshot;
        if (snapshots.TryGetValue(digest, out var cached)) return cached;
        var manifest = await Read(store, digest, ct);
        using var json = JsonDocument.Parse(manifest.Text, new JsonDocumentOptions { MaxDepth = 256 });
        var root = json.RootElement;
        var generation = root.GetProperty("generation").GetInt64();
        if (generation < 1 || root.GetProperty("contractId").GetString() != "host-catalog.v1")
            throw new InvalidDataException("HOST_CATALOG_INVALID");
        var result = new Dictionary<(string, string), CatalogDocument>();
        foreach (var entry in root.GetProperty("capabilities").EnumerateArray())
        {
            var ns = entry.GetProperty("namespaceId").GetString();
            var id = entry.GetProperty("capabilityId").GetString();
            var document = await Read(store, entry.GetProperty("documentDigest").GetString() ?? "", ct);
            using var body = JsonDocument.Parse(document.Text, new JsonDocumentOptions { MaxDepth = 256 });
            var declaration = body.RootElement;
            if (string.IsNullOrWhiteSpace(ns) || string.IsNullOrWhiteSpace(id)
                || declaration.GetProperty("contractId").GetString() != "sfx-api-host-capability.v1"
                || declaration.GetProperty("namespaceId").GetString() != ns
                || declaration.GetProperty("capabilityId").GetString() != id
                || !result.TryAdd((ns, id), document))
                throw new InvalidDataException("HOST_CATALOG_INVALID");
        }
        var snapshot = new CatalogSnapshot(manifest, generation, result.ToFrozenDictionary());
        if (snapshots.Count >= 32) snapshots.Remove(snapshots.Keys.First());
        snapshots.Add(digest, snapshot);
        return snapshot;
    }

    internal async Task<CatalogSnapshot> Pinned(CatalogObjects store, string digest, long generation, CancellationToken ct)
    {
        await gate.WaitAsync(ct);
        try
        {
            var snapshot = await Load(store, digest, ct);
            if (snapshot.Generation != generation)
                throw new InvalidDataException("HOST_CATALOG_GENERATION_INVALID");
            return snapshot;
        }
        finally { gate.Release(); }
    }

    internal async Task<CatalogSelection> Current(CatalogObjects store, CancellationToken ct)
    {
        await gate.WaitAsync(ct);
        try
        {
            if (attempted is null || clock.GetElapsedTime(attempted.Value) >= refresh)
            {
                attempted = clock.GetTimestamp();
                try
                {
                    var pointer = await store.Active(ct);
                    var observed = clock.GetTimestamp();
                    // Once a new pointer is observed, even a transient document failure
                    // must never make the superseded snapshot current again.
                    if (active?.Snapshot.Manifest.Digest != pointer.Digest) active = null;
                    var snapshot = await Load(store, pointer.Digest, ct);
                    active = new CatalogSelection(snapshot, pointer.Generation);
                    confirmed = observed;
                    failure = null;
                }
                catch (OperationCanceledException) when (ct.IsCancellationRequested)
                {
                    attempted = null;
                    throw;
                }
                catch (Exception e) when (e is TimeoutException or OperationCanceledException ||
                    e is HttpRequestException { StatusCode: null or HttpStatusCode.RequestTimeout
                        or HttpStatusCode.TooManyRequests or >= HttpStatusCode.InternalServerError })
                {
                    failure = e;
                }
                catch
                {
                    active = null;
                    confirmed = null;
                    failure = null;
                    throw;
                }
            }
            if (active is null || confirmed is null || clock.GetElapsedTime(confirmed.Value) >= stale)
                throw new InvalidOperationException("HOST_CATALOG_STALE", failure);
            return active;
        }
        finally { gate.Release(); }
    }
}

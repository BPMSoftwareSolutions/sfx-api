package sfx.hosted.channel;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * The trusted channel's material for a Java kernel (SDA host-bound port sda-kernel-trusted-channel-port.v1, H2).
 *
 * <p>It reads what C#'s {@code TrustedInvocationAuthority.VerificationFromEnvironment} reads: the seal key from
 * {@code SDA_TRUSTED_INVOCATION_CHANNEL_KEY} and the optional key id from {@code SDA_TRUSTED_INVOCATION_KEY_ID}. No key
 * answers null, so a carried context cannot verify and is refused, as in C#. The kernel registers the key as a
 * released credential before anything can observe it (SDA HostBoundPorts.java).
 */
public final class TrustedChannel {
    static final String KEY = "SDA_TRUSTED_INVOCATION_CHANNEL_KEY";
    static final String KEY_ID = "SDA_TRUSTED_INVOCATION_KEY_ID";

    private TrustedChannel() {}

    /** The bound port's export: the channel's material, or null when the host provisions no key. */
    public static Map<String, Object> material(Map<String, Object> configuration) {
        return fromEnvironment(System.getenv());
    }

    static Map<String, Object> fromEnvironment(Map<String, String> environment) {
        String key = environment.get(KEY);
        if (key == null || key.isEmpty()) return null;
        Map<String, Object> material = new LinkedHashMap<>();
        material.put("channelKey", key);
        String keyId = environment.get(KEY_ID);
        if (keyId != null && !keyId.isEmpty()) material.put("keyId", keyId);
        return material;
    }
}

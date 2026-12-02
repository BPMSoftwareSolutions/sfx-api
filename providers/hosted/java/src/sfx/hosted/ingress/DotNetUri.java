package sfx.hosted.ingress;

import java.util.Objects;

/**
 * The slice of .NET 10's {@code System.Uri} that the HTTP ingress program runs, exact to the char.
 *
 * <p>The ingress program ({@code providers/sfx-api-ingress.dependency.json}, operation {@code resolve-request}) builds
 * {@code new Uri("http://sfx-api.local" + target)}, reads {@code LocalPath} and
 * {@code GetComponents(UriComponents.Query, UriFormat.UriEscaped)}, and later builds
 * {@code new Uri("http://sfx-api.local/?{" + queryJoined + "}")} and reads
 * {@code GetComponents(UriComponents.Query, UriFormat.Unescaped)}. This class answers those calls for every string that
 * starts with {@code http://sfx-api.local}, whatever follows, and refuses any other string with
 * {@link UnsupportedOperationException}.
 *
 * <p>It is a port of System.Private.Uri (dotnet/runtime release/10.0), run under InvariantGlobalization as the image
 * runs it. Each method names the .NET method it mirrors. Branches that the http syntax
 * ({@code UriParser.HttpUri}, {@code UriSyntaxFlags} {@code MustHaveAuthority | MayHaveUserInfo | MayHavePort |
 * MayHavePath | MayHaveQuery | MayHaveFragment | AllowUncHost | AllowAnInternetHost | PathIsRooted |
 * ConvertPathSlashes | CompressPath | CanonicalizeAsFilePath | AllowIdn | AllowIriParsing}) can never take are left
 * out, and so are flags that nothing read here depends on (scheme, user info, host and fragment canonicality, the
 * host string, IRI canonicality). {@code tests/reference/dotnet-uri.reference.json} pins .NET's own answers.
 */
public final class DotNetUri {
    /** .NET's {@code UriFormatException}, with its message. */
    public static final class FormatException extends IllegalArgumentException {
        private static final long serialVersionUID = 1L;

        FormatException(String message) {
            super(message);
        }
    }

    /** The only strings this port accepts start with this. */
    public static final String PREFIX = "http://sfx-api.local";

    /** {@code UriComponents.Query}. */
    public static final int QUERY = 0x20;
    /** {@code UriFormat.UriEscaped}. */
    public static final int URI_ESCAPED = 1;
    /** {@code UriFormat.Unescaped}. */
    public static final int UNESCAPED = 2;

    // UriComponents
    private static final int USER_INFO = 0x2;
    private static final int PATH = 0x10;
    private static final int FRAGMENT = 0x40;

    // Uri.Flags
    private static final long PATH_NOT_CANONICAL = 1L << 4;
    private static final long QUERY_NOT_CANONICAL = 1L << 5;
    private static final long CANNOT_DISPLAY_CANONICAL = 0x7FL;
    private static final long E_PATH_NOT_CANONICAL = 1L << 10;
    private static final long E_QUERY_NOT_CANONICAL = 1L << 11;
    private static final long SHOULD_BE_COMPRESSED = 1L << 13;
    private static final long FIRST_SLASH_ABSENT = 1L << 14;
    private static final long BACKSLASH_IN_PATH = 1L << 15;
    private static final long INDEX_MASK = 0xFFFFFFFFL;
    private static final long HOST_TYPE_MASK = 7L << 32;
    private static final long HOST_NOT_PARSED = 0;
    private static final long IPV6_HOST_TYPE = 1L << 32;
    private static final long IPV4_HOST_TYPE = 2L << 32;
    private static final long DNS_HOST_TYPE = 3L << 32;
    private static final long UNC_HOST_TYPE = 4L << 32;
    private static final long AUTHORITY_FOUND = 1L << 36;
    private static final long HAS_UNICODE = 1L << 49;

    // Uri.Check
    private static final int ESCAPED_CANONICAL = 0x1;
    private static final int DISPLAY_CANONICAL = 0x2;
    private static final int DOT_SLASH_ATTN = 0x4;
    private static final int BACKSLASH_IN_PATH_CHECK = 0x10;

    // ParsingError
    private static final int NONE = 0;
    private static final int BAD_HOST_NAME = 8;
    private static final int BAD_PORT = 10;

    private static final char C_DUMMY_CHAR = (char) 0xFFFF;
    private static final long IPV4_INVALID = -1;

    /** {@code UriHelper.RFC3986ReservedMarks}. */
    private static final String RFC3986_RESERVED_MARKS = ";/?:@&=+$,#[]!'()*";
    /** {@code UriHelper.UnreservedReservedExceptHash}. */
    private static final String UNRESERVED_RESERVED_EXCEPT_HASH =
        "!$&'()*+,-./0123456789:;=?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[]_abcdefghijklmnopqrstuvwxyz~";

    private String string;                 // Uri._string
    private String originalUnicodeString;  // Uri._originalUnicodeString, set only with HasUnicode
    private long flags;                    // Uri._flags
    private int offsetPath;                // UriInfo.Offset
    private int offsetQuery;
    private int offsetFragment;
    private int parseError;                // CheckAuthorityHelper's ref ParsingError
    private String newHost;                // CheckAuthorityHelper's ref string newHost

    /** {@code new Uri(uriString)}. */
    public static DotNetUri parse(String uriString) {
        Objects.requireNonNull(uriString, "uriString");
        if (!uriString.startsWith(PREFIX)) {
            throw new UnsupportedOperationException("DotNetUri mirrors System.Uri only for strings that start with " + PREFIX);
        }
        return new DotNetUri(uriString);
    }

    /** {@code Uri.CreateThis} and {@code Uri.InitializeUri} for an absolute http string. */
    private DotNetUri(String uri) {
        string = uri;
        // Uri.ParseScheme: the fast path for "http:" selects UriParser.HttpUri and indexes past the colon.
        flags = 5;
        // Uri.InitializeUri
        if (checkForUnicodeOrEscapedUnreserved(string)) {
            flags |= HAS_UNICODE;
            originalUnicodeString = string;
        }
        int err = privateParseMinimal();
        if (err != NONE) {
            // With HasUnicode .NET runs EnsureParseRemaining on the half-parsed instance before it throws. Nothing in
            // CreateUriInfo or ParseRemaining throws, so the exception is always the parse error's.
            throw formatException(err);
        }
        // .NET runs these here when HasUnicode and on the first property read otherwise. They cannot fail.
        createUriInfo();
        parseRemaining();
    }

    /** {@code Uri.LocalPath}. */
    public String getLocalPath() {
        // Uri.GetLocalPath: neither a UNC nor a DOS path, so the unescaped canonical path.
        return getUnescapedPath();
    }

    /** {@code Uri.GetComponents(components, format)} for {@code UriComponents.Query} as UriEscaped or Unescaped. */
    public String getComponents(int components, int format) {
        if (components != QUERY || (format != URI_ESCAPED && format != UNESCAPED)) {
            throw new UnsupportedOperationException("DotNetUri mirrors GetComponents only for Query as UriEscaped or Unescaped");
        }
        // Uri.GetComponentsHelper
        return format == URI_ESCAPED ? getEscapedQuery() : getUnescapedQuery();
    }

    // ------------------------------------------------------------------ construction

    private static FormatException formatException(int err) {
        // Uri.GetException
        switch (err) {
            case BAD_HOST_NAME:
                return new FormatException("Invalid URI: The hostname could not be parsed.");
            case BAD_PORT:
                return new FormatException("Invalid URI: Invalid port specified.");
            default:
                throw new IllegalStateException("unmirrored parsing error " + err);
        }
    }

    /**
     * {@code Uri.CheckForUnicodeOrEscapedUnreserved}: any non-ASCII char, or an escape that decodes to non-ASCII, to an
     * unreserved char or to nothing (bad hex), makes the whole string go through IRI normalization.
     */
    private static boolean checkForUnicodeOrEscapedUnreserved(String data) {
        for (int i = 0; i < data.length(); i++) {
            char c = data.charAt(i);
            if (c == '%') {
                if (i + 2 < data.length()) {
                    char value = decodeHexChars(data.charAt(i + 1), data.charAt(i + 2));
                    if (value > 0x7F || isUnreserved(value)) return true;
                    i += 2;
                }
            } else if (c > 0x7F) {
                return true;
            }
        }
        return false;
    }

    /**
     * {@code Uri.PrivateParseMinimal} for the http syntax and the prefix: the string continues "//" and then a non-empty
     * authority, so neither BadAuthority nor the empty-authority BadHostName can arise.
     */
    private int privateParseMinimal() {
        int idx = (int) (flags & INDEX_MASK);
        flags &= ~INDEX_MASK;
        String p = string;

        // Cut trailing spaces in _string. (.NET's loop leaves one space when nothing but spaces follows the scheme; the
        // prefix rules that out.)
        int length = lengthWithoutTrailingSpaces(p, p.length(), idx);

        // The http syntax has neither AllowEmptyHost nor AllowDOSPath, so no DOS, UNC or Unix path is looked for.
        // STEP 1.5: MustHaveAuthority, and the prefix supplies "//"
        flags |= AUTHORITY_FOUND;
        idx += 2;

        // STEP 2: Check the syntax of authority expecting at least one character in it
        parseError = NONE;
        newHost = null;
        idx = checkAuthorityHelper(p, idx, length);
        if (parseError != NONE) return parseError;

        // (BadAuthorityTerminator, a '\\' ending the host, cannot arise for http: CheckAuthorityHelper untypes a host
        // that '\\' ends, which makes it BadHostName.)
        if (newHost != null) string = newHost;

        flags |= idx;
        return NONE;
    }

    /** {@code Uri.CheckAuthorityHelper} for the http syntax. Returns the host's end; sets {@code parseError}. */
    private int checkAuthorityHelper(String p, int idx, int length) {
        int end = length;
        int startInput = idx;
        int start = idx;
        boolean hasUnicode = (flags & HAS_UNICODE) != 0;

        if (hasUnicode) newHost = originalUnicodeString.substring(0, startInput);

        // (The empty authority special case cannot arise: the prefix's host starts here.)
        char ch = p.charAt(idx);

        // MayHaveUserInfo; the loop always breaks, at end - 1 at the latest
        for (; ; ++start) {
            char c = p.charAt(start);
            if (start == end - 1 || c == '?' || c == '#' || c == '\\' || c == '/') {
                start = idx;
                break;
            } else if (c == '@') {
                // HasUserInfo
                if (hasUnicode) newHost += escapeUnescapeIri(p, startInput, start + 1, USER_INFO);
                ++start;
                ch = p.charAt(start);
                break;
            }
        }

        int[] endRef = {end};
        if (ch == '[' && ipv6IsValid(p, start + 1, endRef)) {
            end = endRef[0];
            flags |= IPV6_HOST_TYPE;
            if (hasUnicode) newHost += p.substring(start, end);
        } else if (isAsciiDigit(ch) && ipv4ParseNonCanonical(p, start, endRef, true) != IPV4_INVALID) {
            // IPv4AddressHelper.IsValid(allowIPv6: false, notImplicitFile: true, unknownScheme: false)
            end = endRef[0];
            flags |= IPV4_HOST_TYPE;
            if (hasUnicode) newHost += p.substring(start, end);
        } else {
            // ParseNonCanonical moves the end to a terminator it reached even when the number then overflows.
            end = endRef[0];
            int domainNameLength = domainNameIsValidIri(p, start, end);
            if (domainNameLength >= 0) {
                end = start + domainNameLength;
                // CheckAuthorityHelperHandleDnsIri
                flags |= DNS_HOST_TYPE;
                if (hasUnicode) {
                    // UriHelper.NormalizeAndConcat: NFC normalization is the identity under InvariantGlobalization.
                    newHost += stripBidiControlCharacters(p.substring(start, end));
                }
            } else {
                // AllowUncHost: this must remain as the last check before BasicHost type
                int uncEnd = uncNameIsValid(p, start, end);
                if (uncEnd >= 0) {
                    end = uncEnd;
                    if (end - start <= 256) {
                        flags |= UNC_HOST_TYPE;
                        if (hasUnicode) newHost += p.substring(start, end);
                    }
                }
            }
        }

        // The deal here is that we won't allow '\' host terminator except for the File scheme
        if (end < length && p.charAt(end) == '\\' && (flags & HOST_TYPE_MASK) != HOST_NOT_PARSED) {
            flags &= ~HOST_TYPE_MASK;
        } else if (end < length && p.charAt(end) == ':') {
            // MayHavePort
            int port = 0;
            int startPort = end;
            for (idx = end + 1; idx < length; ++idx) {
                int val = p.charAt(idx) - '0';
                if (val >= 0 && val <= 9) {
                    if ((port = (port * 10 + val)) > 0xFFFF) break;
                } else if (val == ('/' - '0') || val == ('?' - '0') || val == ('#' - '0')) {
                    break;
                } else {
                    // http has no AllowAnyOtherHost
                    parseError = BAD_PORT;
                    return idx;
                }
            }
            if (port > 0xFFFF) {
                parseError = BAD_PORT;
                return idx;
            }
            if (hasUnicode) newHost += p.substring(startPort, idx);
        }

        // check on whether nothing has worked out; http MustHaveAuthority
        if ((flags & HOST_TYPE_MASK) == HOST_NOT_PARSED) {
            parseError = BAD_HOST_NAME;
            return idx;
        }
        return end;
    }

    /**
     * {@code Uri.CreateUriInfo}: the path starts after the host and the port's digits. (The host type is never
     * UnknownHostType, which comes only with BadHostName, and the port's value and flags are not read here.)
     */
    private void createUriInfo() {
        int idx = (int) (flags & INDEX_MASK);
        flags &= ~INDEX_MASK;

        // The end of the parsed host indexes the user's string, which is _originalUnicodeString with HasUnicode.
        String userString = originalUnicodeString != null ? originalUnicodeString : string;
        int end = userString.length();
        if (idx < end && userString.charAt(idx) == ':') {
            // The first char after ':' starts the port only if it is a digit; then every digit that follows is the port's.
            if (++idx < end && isAsciiDigit(userString.charAt(idx))) {
                for (++idx; idx < end && isAsciiDigit(userString.charAt(idx)); ++idx) {
                    // the port's digits
                }
            }
        }
        offsetPath = idx;
    }

    /** {@code Uri.ParseRemaining}: IRI normalization, then the path, query and fragment offsets and flags. */
    private void parseRemaining() {
        long cF = 0;
        boolean buildIriStringFromPath = (flags & HAS_UNICODE) != 0;
        String original = originalUnicodeString;

        int idx = 0; // _info.Offset.Scheme
        int length = lengthWithoutTrailingSpaces(string, string.length(), idx);
        // (The scheme and user info checks set only flags that nothing here reads.)

        idx = offsetPath;
        int origIdx = offsetPath;
        if (buildIriStringFromPath) {
            offsetPath = string.length();
            idx = offsetPath;

            int offset = origIdx;
            int index = indexOfQueryOrFragment(original, origIdx);
            origIdx = index == -1 ? original.length() : index;
            string = string + escapeUnescapeIri(original, offset, origIdx, PATH);
            length = string.length();
            // We need to be sure that there isn't a '?' separated from the path by spaces.
            if (string.equals(original)) length = lengthWithoutTrailingSpaces(string, length, idx);
        }

        int[] idxRef = {idx};
        int result = checkCanonical(string, idxRef, length, '?');
        idx = idxRef[0];

        // AuthorityFound and PathIsRooted: for an authority based Uri a path should start with "/"
        if (offsetPath == length || (charAt(string, offsetPath) != '/' && charAt(string, offsetPath) != '\\')) {
            cF |= FIRST_SLASH_ABSENT;
        }

        // Check the need for compression or backslashes conversion (AuthorityFound; ConvertPathSlashes and CompressPath)
        if ((result & BACKSLASH_IN_PATH_CHECK) != 0) cF |= E_PATH_NOT_CANONICAL | PATH_NOT_CANONICAL;
        if ((cF & E_PATH_NOT_CANONICAL) != 0 || (result & DOT_SLASH_ATTN) != 0) cF |= SHOULD_BE_COMPRESSED;
        if ((result & BACKSLASH_IN_PATH_CHECK) != 0) cF |= BACKSLASH_IN_PATH;
        if ((result & DISPLAY_CANONICAL) == 0) cF |= PATH_NOT_CANONICAL;
        if ((result & ESCAPED_CANONICAL) == 0) cF |= E_PATH_NOT_CANONICAL;

        // Now we've got to parse the Query if any. Note that Query requires the presence of '?'
        if (buildIriStringFromPath) {
            int offset = origIdx;
            if (origIdx < original.length() && original.charAt(origIdx) == '?') {
                ++origIdx; // This is to exclude first '?' character from checking
                int index = original.indexOf('#', origIdx);
                origIdx = index == -1 ? original.length() : index;
                string = string + escapeUnescapeIri(original, offset, origIdx, QUERY);
                length = string.length();
                // We need to be sure that there isn't a '#' separated from the query by spaces.
                if (string.equals(original)) length = lengthWithoutTrailingSpaces(string, length, idx);
            }
        }
        offsetQuery = idx;
        if (idx < length && string.charAt(idx) == '?') {
            ++idx; // This is to exclude first '?' character from checking
            idxRef[0] = idx;
            result = checkCanonical(string, idxRef, length, '#');
            idx = idxRef[0];
            if ((result & DISPLAY_CANONICAL) == 0) cF |= QUERY_NOT_CANONICAL;
            if ((result & (ESCAPED_CANONICAL | BACKSLASH_IN_PATH_CHECK)) != ESCAPED_CANONICAL) cF |= E_QUERY_NOT_CANONICAL;
        }

        // Now we've got to parse the Fragment if any. Note that Fragment requires the presence of '#'
        if (buildIriStringFromPath && origIdx < original.length()) {
            // the path and the query ended at this '#'
            string = string + escapeUnescapeIri(original, origIdx, original.length(), FRAGMENT);
        }
        offsetFragment = idx;
        // (The fragment's own check, to its trimmed end, sets only fragment flags.)

        flags |= cF;
    }

    /**
     * {@code Uri.CheckCanonical} for the path (delimiter '?', which '#' also ends) and the query (delimiter '#'): whether
     * the component needs escaping or unescaping, where it ends, and whether the path needs compression. The fragment's
     * check, the only one that meets an unescaped '#', is not run. Only the results this port reads are kept.
     */
    private static int checkCanonical(String str, int[] idxRef, int end, char delim) {
        int res = 0;
        boolean needsEscaping = false;
        boolean foundEscaping = false;
        int i = idxRef[0];
        for (; i < end; ++i) {
            char c = str.charAt(i);
            // Control chars usually should be escaped in any case
            if (c <= '\u001F' || (c >= '\u007F' && c <= '\u009F')) {
                needsEscaping = true;
                foundEscaping = true;
            } else if (c > '~') {
                needsEscaping = true;
            } else if (c == delim) {
                break;
            } else if (delim == '?' && c == '#') {
                // this is a special case when deciding on Query/Fragment (MayHaveFragment)
                break;
            } else if (c == '?') {
                // http MayHaveQuery: nothing to do
            } else if (c == '/' || c == '\\') {
                if ((res & BACKSLASH_IN_PATH_CHECK) == 0 && c == '\\') res |= BACKSLASH_IN_PATH_CHECK;
                if ((res & DOT_SLASH_ATTN) == 0 && i + 1 != end && (str.charAt(i + 1) == '/' || str.charAt(i + 1) == '\\')) {
                    res |= DOT_SLASH_ATTN;
                }
            } else if (c == '.') {
                // .NET's precedence: ((res & DotSlashAttn) == 0 && i + 1 == end) || str[i + 1] is one of . / \ ? #,
                // where str[i + 1] may read past the end: the next char of the string or its terminating NUL.
                char next = charAt(str, i + 1);
                if (((res & DOT_SLASH_ATTN) == 0 && i + 1 == end) || next == '.' || next == '/' || next == '\\'
                    || next == '?' || next == '#') {
                    res |= DOT_SLASH_ATTN;
                }
            } else if ((c <= '"' && c != '!') || (c >= '[' && c <= '^') || c == '>' || c == '<' || c == '`') {
                needsEscaping = true;
            } else if (c >= '{' && c <= '}') {
                needsEscaping = true;
            } else if (c == '%') {
                foundEscaping = true;
                // try unescape a byte hex escaping
                if (i + 2 < end && decodeHexChars(str.charAt(i + 1), str.charAt(i + 2)) != C_DUMMY_CHAR) {
                    i += 2;
                    continue;
                }
                // otherwise we follow to non escaped case
                needsEscaping = true;
            }
        }

        if (foundEscaping) {
            if (!needsEscaping) res |= ESCAPED_CANONICAL;
        } else {
            res |= DISPLAY_CANONICAL;
            if (!needsEscaping) res |= ESCAPED_CANONICAL;
        }
        idxRef[0] = i;
        return res;
    }

    // ------------------------------------------------------------------ hosts

    /** {@code IPv6AddressHelper.InternalIsValid(validateStrictAddress: false)}; on success moves {@code end[0]} past ']'. */
    private static boolean ipv6IsValid(String name, int start, int[] end) {
        int sequenceCount = 0;
        int sequenceLength = 0;
        boolean haveCompressor = false;
        boolean haveIPv4Address = false;
        boolean havePrefix = false;
        boolean expectingNumber = true;
        int lastSequence = 1;
        int e = end[0];

        // Starting with a colon character is only valid if another colon follows.
        if (charAt(name, start) == ':' && (start + 1 >= e || charAt(name, start + 1) != ':')) return false;

        int i;
        for (i = start; i < e; ++i) {
            char c = name.charAt(i);
            if (havePrefix ? isAsciiDigit(c) : isAsciiHexDigit(c)) {
                ++sequenceLength;
                expectingNumber = false;
                continue;
            }
            if (sequenceLength > 4) return false;
            if (sequenceLength != 0) {
                ++sequenceCount;
                lastSequence = i - sequenceLength;
            }
            if (c == '%') {
                // accept anything in scopeID
                while (true) {
                    if (++i == e) return false; // no closing ']', fail
                    if (name.charAt(i) == ']') {
                        c = ']';
                        break;
                    }
                    if (name.charAt(i) == '/') {
                        c = '/';
                        break;
                    }
                }
            }
            if (c == ']') {
                start = i;
                i = e; // the loop's increment makes i = end + 1
                continue;
            } else if (c == ':') {
                if (name.charAt(i - 1) == ':') { // (i > 0: i is past '[')
                    if (haveCompressor) return false; // can only have one per IPv6 address
                    haveCompressor = true;
                    expectingNumber = false;
                } else {
                    expectingNumber = true;
                }
            } else if (c == '/') {
                if (sequenceCount == 0 || havePrefix) return false;
                havePrefix = true;
                expectingNumber = true;
            } else if (c == '.') {
                if (haveIPv4Address) return false;
                int ipv4End = ipv4IsValidCanonical(name, lastSequence, e);
                if (ipv4End < 0) return false;
                i = ipv4End;
                // ipv4 address takes 2 slots in ipv6 address, one was just counted meeting the '.'
                ++sequenceCount;
                haveIPv4Address = true;
                --i; // it will be incremented back on the next loop
            } else {
                return false;
            }
            sequenceLength = 0;
        }

        // if the last token was a prefix, check number of digits
        if (havePrefix && (sequenceLength < 1 || sequenceLength > 2)) return false;

        int expectedSequenceCount = 8 + (havePrefix ? 1 : 0);
        if (!expectingNumber && sequenceLength <= 4
            && (haveCompressor ? sequenceCount < expectedSequenceCount : sequenceCount == expectedSequenceCount)) {
            if (i == e + 1) {
                // ']' was found
                end[0] = start + 1;
                return true;
            }
        }
        return false;
    }

    /**
     * {@code IPv4AddressHelper.IsValidCanonical(allowIPv6: true)}: an IPv4 address nested inside an IPv6 literal, ended by
     * ']', '/' or '%'. Returns the new end, or -1.
     */
    private static int ipv4IsValidCanonical(String name, int start, int end) {
        int dots = 0;
        long number = 0;
        boolean haveNumber = false;
        boolean firstCharIsZero = false;
        while (start < end) {
            int ch = name.charAt(start);
            if (ch == ']' || ch == '/' || ch == '%') break;
            int parsedCharacter = ch - '0';
            if (parsedCharacter >= 0 && parsedCharacter < 10) {
                // A number starting with zero should be interpreted in base 8 / octal
                if (!haveNumber && parsedCharacter == 0) {
                    if (start + 1 < end && name.charAt(start + 1) == '0') return -1; // 00 is not allowed as a prefix.
                    firstCharIsZero = true;
                }
                haveNumber = true;
                number = number * 10 + parsedCharacter;
                if (number > 255) return -1;
            } else if (ch == '.') {
                if (!haveNumber || (number > 0 && firstCharIsZero)) return -1; // 0 is not allowed to prefix a number.
                ++dots;
                haveNumber = false;
                number = 0;
                firstCharIsZero = false;
            } else {
                return -1;
            }
            ++start;
        }
        return (dots == 3) && haveNumber ? start : -1;
    }

    /**
     * {@code IPv4AddressHelper.ParseNonCanonical}: any canonical or non-canonical IPv4 form. It moves {@code end[0]}
     * to a terminator it reaches before it checks the last part for overflow, as .NET does.
     */
    private static long ipv4ParseNonCanonical(String name, int start, int[] endRef, boolean notImplicitFile) {
        int end = endRef[0];
        int numberBase;
        int ch = 0;
        long[] parts = new long[3];
        long currentValue = 0;
        boolean atLeastOneChar = false;
        int dotCount = 0;
        int current = start;

        for (; current < end; current++) {
            ch = name.charAt(current);
            currentValue = 0;
            numberBase = 10;
            if (ch == '0') {
                current++;
                atLeastOneChar = true;
                if (current < end) {
                    ch = name.charAt(current);
                    if (ch == 'x' || ch == 'X') {
                        numberBase = 16;
                        current++;
                        atLeastOneChar = false;
                    } else {
                        numberBase = 8;
                    }
                }
            }
            // Parse this section
            for (; current < end; current++) {
                ch = name.charAt(current);
                int digitValue = hexFromChar(ch);
                if (digitValue >= numberBase) break; // Invalid/terminator
                currentValue = (currentValue * numberBase) + digitValue;
                if (currentValue > 0xFFFFFFFFL) return IPV4_INVALID; // Overflow
                atLeastOneChar = true;
            }
            if (current < end && ch == '.') {
                if (dotCount >= 3 || !atLeastOneChar || currentValue > 0xFF) return IPV4_INVALID;
                parts[dotCount] = currentValue;
                dotCount++;
                atLeastOneChar = false;
                continue;
            }
            // We don't get here unless we find an invalid character or a terminator
            break;
        }

        // Terminators
        if (!atLeastOneChar) {
            return IPV4_INVALID; // Empty trailing segment: 1.1.1.
        } else if (current >= end) {
            // end of string, allowed
        } else if (ch == '/' || ch == '\\' || (notImplicitFile && (ch == ':' || ch == '?' || ch == '#'))) {
            endRef[0] = current;
        } else {
            return IPV4_INVALID; // not a valid terminating character
        }

        switch (dotCount) {
            case 0:
                return currentValue;
            case 1:
                return currentValue > 0xFFFFFF ? IPV4_INVALID : (parts[0] << 24) | currentValue;
            case 2:
                return currentValue > 0xFFFF ? IPV4_INVALID : (parts[0] << 24) | (parts[1] << 16) | currentValue;
            case 3:
                return currentValue > 0xFF ? IPV4_INVALID : (parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | currentValue;
            default:
                return IPV4_INVALID;
        }
    }

    /** {@code DomainNameHelper.IsValid(iri: true, notImplicitFile: true)} over {@code [start, end)}; the length, or -1. */
    private static int domainNameIsValidIri(String hostname, int start, int end) {
        int hostEnd = end;
        for (int k = start; k < end; k++) {
            char c = hostname.charAt(k);
            if (isIriInvalidHostChar(c)) {
                if (c == '/' || c == '\\' || c == ':' || c == '?' || c == '#') {
                    hostEnd = k;
                    break;
                }
                return -1;
            }
        }

        int length = hostEnd - start;
        if (length == 0) return -1;

        // <label> -> <alphanum> [<alphanum> | <hyphen> | <underscore>] * 62
        int labelStart = start;
        while (true) {
            char firstChar = hostname.charAt(labelStart);
            if (firstChar < 0xA0 && !isAsciiLetterOrDigit(firstChar)) return -1;

            int dotIndex = -1;
            for (int k = labelStart; k < hostEnd; k++) {
                char c = hostname.charAt(k);
                if (c == '.' || c == '\u3002' || c == '\uFF0E' || c == '\uFF61') {
                    dotIndex = k - labelStart;
                    break;
                }
            }
            int labelLength = dotIndex < 0 ? hostEnd - labelStart : dotIndex;

            boolean ascii = true;
            for (int k = labelStart; k < labelStart + labelLength; k++) {
                if (hostname.charAt(k) > 0x7F) ascii = false;
            }
            if (!ascii) {
                int extra = 4; // Account for the ACE prefix ("xn--")
                for (int k = labelStart; k < labelStart + labelLength; k++) {
                    if (hostname.charAt(k) > 0xFF) extra++; // counts for two octets
                }
                labelLength += extra;
            }
            if (labelLength < 1 || labelLength > 63) return -1;

            if (dotIndex < 0) return length; // We validated the last label
            labelStart += dotIndex + 1;
            if (labelStart == hostEnd) return length; // Hostname ended with a dot
        }
    }

    /** {@code DomainNameHelper.s_iriInvalidChars}. */
    private static boolean isIriInvalidHostChar(char c) {
        if (c <= 0x20 || (c >= 0x7F && c <= 0x9F)) return true;
        return c < 0x7F && "!\"#$%&'()*+,/:;<=>?@[\\]^`{|}~".indexOf(c) >= 0;
    }

    /** {@code UncNameHelper.IsValid(notImplicitFile: true)}; returns the new end, or -1. */
    private static int uncNameIsValid(String name, int start, int end) {
        // (start == end cannot arise: the host has at least one char before its end.)

        // First segment could consist of only '_' or '-' but it cannot be all digits or empty
        boolean validShortName = false;
        int i = start;
        for (; i < end; ++i) {
            char c = name.charAt(i);
            if (c == '/' || c == '\\' || c == ':' || c == '?' || c == '#') {
                end = i;
                break;
            } else if (c == '.') {
                ++i;
                break;
            }
            if (isDotNetLetter(c) || c == '-' || c == '_') {
                validShortName = true;
            } else if (!isAsciiDigit(c)) {
                return -1;
            }
        }
        if (!validShortName) return -1;

        // Subsequent segments must start with a letter or a digit
        for (; i < end; ++i) {
            char c = name.charAt(i);
            if (c == '/' || c == '\\' || c == ':' || c == '?' || c == '#') {
                end = i;
                break;
            } else if (c == '.') {
                if (!validShortName || ((i - 1) >= start && name.charAt(i - 1) == '.')) return -1;
                validShortName = false;
            } else if (c == '-' || c == '_') {
                if (!validShortName) return -1;
            } else if (isDotNetLetter(c) || isAsciiDigit(c)) {
                if (!validShortName) validShortName = true;
            } else {
                return -1;
            }
        }

        // last segment can end with the dot. (Here i > start, and a segment left without a letter or digit can only be
        // one that ends with the dot, so the name is valid.)
        return end;
    }

    /** {@code UriHelper.StripBidiControlCharacters}. */
    private static String stripBidiControlCharacters(String s) {
        StringBuilder out = null;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            boolean bidi = c >= '\u200E' && c <= '\u202E' && !(c >= '\u2010' && c <= '\u2029');
            if (bidi && out == null) out = new StringBuilder(s.length()).append(s, 0, i);
            if (!bidi && out != null) out.append(c);
        }
        return out == null ? s : out.toString();
    }

    // ------------------------------------------------------------------ reads

    /** {@code Uri.GetUnescapedParts(UriComponents.Path | UriComponents.KeepDelimiter, UriFormat.Unescaped)}. */
    private String getUnescapedPath() {
        long nonCanonical = flags & CANNOT_DISPLAY_CANONICAL;
        if ((flags & (SHOULD_BE_COMPRESSED | FIRST_SLASH_ABSENT | BACKSLASH_IN_PATH)) != 0) nonCanonical |= PATH_NOT_CANONICAL;
        if ((PATH & nonCanonical) == 0) {
            // GetUriPartsFromUserString(Path | KeepDelimiter); an empty path would be FirstSlashAbsent
            return string.substring(offsetPath, offsetQuery);
        }
        // RecreateParts: the host string it creates first is not part of a path.
        StringBuilder dest = new StringBuilder(string.length());
        getCanonicalPath(dest);
        return dest.toString();
    }

    /** {@code Uri.GetCanonicalPath(formatAs: UriFormat.Unescaped)}. */
    private void getCanonicalPath(StringBuilder dest) {
        if ((flags & FIRST_SLASH_ABSENT) != 0) dest.append('/');
        if (offsetPath == offsetQuery) return;

        int start = dest.length();
        dest.append(string, offsetPath, offsetQuery);
        // (UnescapeOnly before compression needs UnEscapeDotsAndSlashes, which http lacks.)

        if ((flags & SHOULD_BE_COMPRESSED) != 0) {
            // It will also convert back slashes if needed
            char[] span = dest.substring(start).toCharArray();
            int length = compress(span);
            dest.setLength(start);
            dest.append(span, 0, length);
            // (dest[start] == '\\' cannot hold: Compress converted every backslash.)
        }

        if ((flags & PATH_NOT_CANONICAL) != 0) {
            // UnescapeMode.Unescape | UnescapeMode.UnescapeAll
            String copy = dest.substring(start);
            dest.setLength(start);
            unescapeAll(copy, 0, copy.length(), dest, false);
        }
    }

    /** {@code Uri.GetEscapedParts(UriComponents.Query)}. */
    private String getEscapedQuery() {
        // E_*NotCanonical flags shifted onto UriComponents
        long nonCanonical = ((flags & 0xFFFF) & (CANNOT_DISPLAY_CANONICAL << 7)) >> 6;
        if ((QUERY & nonCanonical) == 0) return queryFromUserString();
        // RecreateParts(Query, UriEscaped): the flag needs a '?'
        StringBuilder dest = new StringBuilder();
        escapeString(string, offsetQuery + 1, offsetFragment, dest);
        return dest.toString();
    }

    /** {@code Uri.GetUnescapedParts(UriComponents.Query, UriFormat.Unescaped)}. */
    private String getUnescapedQuery() {
        long nonCanonical = flags & CANNOT_DISPLAY_CANONICAL;
        if ((QUERY & nonCanonical) == 0) return queryFromUserString();
        // RecreateParts(Query, Unescaped), UnescapeMode.Unescape | UnescapeMode.UnescapeAll: the flag needs a '?'
        StringBuilder dest = new StringBuilder();
        unescapeAll(string, offsetQuery + 1, offsetFragment, dest, true);
        return dest.toString();
    }

    /** {@code Uri.GetUriPartsFromUserString(UriComponents.Query)}: strip the '?'. */
    private String queryFromUserString() {
        int delimiterAwareIdx = offsetQuery + 1;
        return delimiterAwareIdx >= offsetFragment ? "" : string.substring(delimiterAwareIdx, offsetFragment);
    }

    // ------------------------------------------------------------------ UriHelper

    /**
     * {@code UriHelper.UnescapeString} in {@code UnescapeMode.Unescape | UnescapeMode.UnescapeAll}, the only mode read
     * here: every valid ASCII escape and every valid UTF-8 escape sequence decodes; bad ones stay as they are.
     */
    private static void unescapeAll(String p, int start, int end, StringBuilder dest, boolean isQuery) {
        for (int next = start; next < end; ) {
            char ch = 0;
            for (; next < end; ++next) {
                if ((ch = p.charAt(next)) == '%') {
                    if (next + 2 < end) {
                        ch = decodeHexChars(p.charAt(next + 1), p.charAt(next + 2));
                        // Unescape a good sequence if full unescape is requested
                        if (ch == C_DUMMY_CHAR) continue;
                        break;
                    }
                    // keep a '%' as part of a bogus sequence
                    continue;
                }
                // (Unescape | UnescapeAll) copies everything else
            }

            // copy off previous characters from input
            dest.append(p, start, next);
            start = next;

            if (next != end) {
                if (ch <= 127) {
                    dest.append(ch);
                    next += 3;
                } else {
                    // Unicode: iriParsing is false in this mode
                    next += unescapePercentEncodedUtf8Sequence(p, next, end - next, dest, isQuery, false);
                }
                start = next;
            }
        }
    }

    /**
     * {@code UriHelper.EscapeString(checkExistingEscaped: true, UriHelper.UnreservedReservedExceptHash)} with
     * {@code EscapeStringToBuilder}.
     */
    private static void escapeString(String s, int from, int to, StringBuilder dest) {
        int i = from;
        while (i < to) {
            char c = s.charAt(i);
            if (c > 0x7F) {
                // Rune.DecodeFromUtf16, with the replacement char for an unpaired surrogate
                int scalar;
                if (Character.isHighSurrogate(c) && i + 1 < to && Character.isLowSurrogate(s.charAt(i + 1))) {
                    scalar = Character.toCodePoint(c, s.charAt(i + 1));
                    i += 2;
                } else {
                    scalar = Character.isSurrogate(c) ? 0xFFFD : c;
                    i += 1;
                }
                percentEncodeScalar(scalar, dest);
                continue;
            }
            if (UNRESERVED_RESERVED_EXCEPT_HASH.indexOf(c) < 0) {
                // If the next two characters are valid escaped ASCII, then just output them as-is.
                if (c == '%' && to - i > 2 && isAsciiHexDigit(s.charAt(i + 1)) && isAsciiHexDigit(s.charAt(i + 2))) {
                    dest.append(s, i, i + 3);
                    i += 3;
                    continue;
                }
                percentEncodeByte(c, dest);
                i++;
                continue;
            }
            dest.append(c);
            i++;
        }
    }

    /**
     * {@code IriHelper.EscapeUnescapeIri}: unescape what IRI allows in the component (neither reserved nor unsafe),
     * keep Unicode that IRI allows, and percent-encode the rest as UTF-8.
     */
    private static String escapeUnescapeIri(String input, int start, int end, int component) {
        StringBuilder dest = new StringBuilder(end - start);
        boolean isQuery = component == QUERY;
        for (int i = start; i < end; ++i) {
            char ch = input.charAt(i);
            if (ch == '%') {
                if (end - i > 2) {
                    ch = decodeHexChars(input.charAt(i + 1), input.charAt(i + 2));
                    // Do not unescape a reserved char (IriHelper.CheckIsReserved: every component here is in AbsoluteUri)
                    if (ch == C_DUMMY_CHAR || ch == '%' || RFC3986_RESERVED_MARKS.indexOf(ch) >= 0 || isNotSafeForUnescape(ch)) {
                        // keep as is
                        dest.append(input, i, i + 3);
                        i += 2;
                    } else if (ch <= 0x7F) {
                        dest.append(ch);
                        i += 2;
                    } else {
                        // possibly utf8 encoded sequence of unicode
                        int charactersRead = unescapePercentEncodedUtf8Sequence(input, i, end - i, dest, isQuery, true);
                        i += charactersRead - 1; // -1 as i will be incremented in the loop
                    }
                } else {
                    dest.append('%');
                }
            } else if (ch > 0x7F) {
                boolean isInIriUnicodeRange;
                boolean surrogatePair = false;
                char ch2 = 0;
                if (Character.isHighSurrogate(ch) && i + 1 < end) {
                    ch2 = input.charAt(i + 1);
                    surrogatePair = Character.isLowSurrogate(ch2);
                    isInIriUnicodeRange = surrogatePair && checkIriUnicodeRange(Character.toCodePoint(ch, ch2), isQuery);
                } else {
                    isInIriUnicodeRange = checkIriUnicodeRange(ch, isQuery);
                }
                if (isInIriUnicodeRange) {
                    dest.append(ch);
                    if (surrogatePair) dest.append(ch2);
                } else {
                    int scalar = surrogatePair ? Character.toCodePoint(ch, ch2) : Character.isSurrogate(ch) ? 0xFFFD : ch;
                    percentEncodeScalar(scalar, dest);
                }
                if (surrogatePair) i++;
            } else {
                dest.append(ch);
            }
        }
        return dest.toString();
    }

    /**
     * {@code IriHelper.CheckIriUnicodeRange}: RFC 3987 ucschar, plus iprivate in a query. A BMP value is checked by
     * ranges; a supplementary one excludes U+xxFFFE..U+xxFFFF, U+E0000..U+E0FFF and, outside a query, planes 15 and 16.
     */
    private static boolean checkIriUnicodeRange(int value, boolean isQuery) {
        if (value <= 0xFFFF) {
            return (value >= 0x00A0 && value <= 0xD7FF)
                || (value >= 0xF900 && value <= 0xFDCF)
                || (value >= 0xFDF0 && value <= 0xFFEF)
                || (isQuery && value >= 0xE000 && value <= 0xF8FF);
        }
        return (value & 0xFFFF) < 0xFFFE && !(value >= 0xE0000 && value <= 0xE0FFF) && (isQuery || value < 0xF0000);
    }

    /**
     * {@code PercentEncodingHelper.UnescapePercentEncodedUTF8Sequence} on {@code input[base, base + length)}, which
     * starts with an escape of a byte above 0x7F. Decodes as many escaped UTF-8 runes as follow and copies the escapes
     * of invalid ones (and, with IRI parsing, of runes outside the IRI ranges) as they are. Returns the chars consumed.
     * The four-byte buffer is kept as .NET keeps it on a little-endian machine.
     */
    private static int unescapePercentEncodedUtf8Sequence(String input, int base, int length, StringBuilder dest,
                                                          boolean isQuery, boolean iriParsing) {
        int fourByteBuffer = 0;
        int bytesLeftInBuffer = 0;
        int totalCharsConsumed = 0;
        int charsToCopy = 0;
        int bytesConsumed = 0;
        int[] decoded = new int[3];

        while (true) { // RefillBuffer
            int i = totalCharsConsumed + (bytesLeftInBuffer * 3);

            // ReadByteFromInput
            boolean haveFourBytes = false;
            while (true) {
                if (length - i <= 2 || input.charAt(base + i) != '%') break;
                int value = input.charAt(base + i + 1);
                int upper = value - 'A';
                if (upper >= 0 && (upper & ~0x20) <= ('F' - 'A')) {
                    value = (value | 0x20) - 'a' + 10;
                } else if (value - '8' >= 0 && value - '8' <= ('9' - '8')) {
                    value -= '0';
                } else {
                    break; // First character wasn't hex or was <= 7F (Ascii)
                }
                int second = input.charAt(base + i + 2) - '0';
                if (second >= 0 && second <= 9) {
                    // second is already [0, 9]
                } else if (second - ('A' - '0') >= 0 && ((second - ('A' - '0')) & ~0x20) <= ('F' - 'A')) {
                    second = ((second + '0') | 0x20) - 'a' + 10;
                } else {
                    break; // Second character wasn't Hex
                }
                value = (value << 4) | second;

                // Rotate the buffer and overwrite the last byte
                fourByteBuffer = (fourByteBuffer >>> 8) | (value << 24);
                if (++bytesLeftInBuffer != 4) {
                    i += 3;
                    continue;
                }
                haveFourBytes = true;
                break;
            }

            if (!haveFourBytes) {
                // NoMoreOrInvalidInput
                if (bytesLeftInBuffer > 1) {
                    // Align the read bytes to the start of the buffer, then DecodeRune
                    if (bytesConsumed == 1) {
                        fourByteBuffer >>>= 8;
                    } else {
                        fourByteBuffer >>>= (32 - (bytesLeftInBuffer << 3));
                    }
                } else {
                    if ((bytesLeftInBuffer | charsToCopy) == 0) return totalCharsConsumed;
                    bytesLeftInBuffer *= 3;
                    dest.append(input, base + totalCharsConsumed - charsToCopy, base + totalCharsConsumed + bytesLeftInBuffer);
                    return totalCharsConsumed + bytesLeftInBuffer;
                }
            }

            // DecodeRune
            decodeFromUtf8(fourByteBuffer, bytesLeftInBuffer, decoded);
            bytesConsumed = decoded[2];
            boolean appended = false;
            if (decoded[0] == RUNE_DONE && (!iriParsing || checkIriUnicodeRange(decoded[1], isQuery))) {
                if (charsToCopy != 0) {
                    dest.append(input, base + totalCharsConsumed - charsToCopy, base + totalCharsConsumed);
                    charsToCopy = 0;
                }
                dest.appendCodePoint(decoded[1]);
                appended = true;
            }
            if (!appended) charsToCopy += bytesConsumed * 3;

            // AfterDecodeRune, then RefillBuffer
            bytesLeftInBuffer -= bytesConsumed;
            totalCharsConsumed += bytesConsumed * 3;
        }
    }

    private static final int RUNE_DONE = 0;
    private static final int RUNE_NEED_MORE_DATA = 1;
    private static final int RUNE_INVALID_DATA = 2;

    /**
     * {@code Rune.DecodeFromUtf8} over the first {@code count} bytes of {@code buffer} in memory order: the maximal
     * subpart of an ill-formed sequence is consumed. Sets {status, scalar, bytesConsumed}. It is called with two to four
     * bytes, the first above 0x7F, so the empty and ASCII cases are left out.
     */
    private static void decodeFromUtf8(int buffer, int count, int[] out) {
        int index = 0;
        int tempValue = byteAt(buffer, 0);
        if (tempValue < 0xC2 || tempValue > 0xF4) {
            invalid(out, 1); // FirstByteInvalid
            return;
        }
        tempValue = (tempValue - 0xC2) << 6;

        index++;
        int thisByteSignExtended = (byte) byteAt(buffer, index);
        if (thisByteSignExtended >= -64) {
            invalid(out, index);
            return;
        }
        tempValue += thisByteSignExtended;
        tempValue += 0x80; // remove the continuation byte marker
        tempValue += (0xC2 - 0xC0) << 6; // remove the leading byte marker
        if (tempValue < 0x0800) {
            finish(out, tempValue, index); // this is a valid 2-byte sequence
            return;
        }
        // overlong 3-byte or out-of-range 4-byte, surrogate, overlong 4-byte
        if (tempValue < ((0xE0 - 0xC0) << 6) + (0xA0 - 0x80) || tempValue > ((0xF4 - 0xC0) << 6) + (0x8F - 0x80)) {
            invalid(out, index);
            return;
        }
        if (tempValue >= ((0xED - 0xC0) << 6) + (0xA0 - 0x80) && tempValue <= ((0xED - 0xC0) << 6) + (0xBF - 0x80)) {
            invalid(out, index);
            return;
        }
        if (tempValue >= ((0xF0 - 0xC0) << 6) && tempValue <= ((0xF0 - 0xC0) << 6) + (0x8F - 0x80)) {
            invalid(out, index);
            return;
        }

        index++;
        if (index >= count) {
            needsMoreData(out, index);
            return;
        }
        thisByteSignExtended = (byte) byteAt(buffer, index);
        if (thisByteSignExtended >= -64) {
            invalid(out, index);
            return;
        }
        tempValue <<= 6;
        tempValue += thisByteSignExtended;
        tempValue += 0x80;
        tempValue -= (0xE0 - 0xC0) << 12;
        if (tempValue <= 0xFFFF) {
            finish(out, tempValue, index); // this is a valid 3-byte sequence
            return;
        }

        index++;
        if (index >= count) {
            needsMoreData(out, index);
            return;
        }
        thisByteSignExtended = (byte) byteAt(buffer, index);
        if (thisByteSignExtended >= -64) {
            invalid(out, index);
            return;
        }
        tempValue <<= 6;
        tempValue += thisByteSignExtended;
        tempValue += 0x80;
        tempValue -= (0xF0 - 0xE0) << 18;
        finish(out, tempValue, index); // this is a valid 4-byte sequence
    }

    private static int byteAt(int buffer, int index) {
        return (buffer >>> (8 * index)) & 0xFF;
    }

    private static void finish(int[] out, int scalar, int index) {
        out[0] = RUNE_DONE;
        out[1] = scalar;
        out[2] = index + 1;
    }

    private static void invalid(int[] out, int index) {
        out[0] = RUNE_INVALID_DATA;
        out[1] = 0xFFFD;
        out[2] = index;
    }

    private static void needsMoreData(int[] out, int index) {
        out[0] = RUNE_NEED_MORE_DATA;
        out[1] = 0xFFFD;
        out[2] = index;
    }

    /**
     * {@code UriHelper.Compress(convertPathSlashes: true, canonicalizeAsFilePath: true)}, as http calls it on a non-empty
     * path: converts backslashes and removes "/./" and "/../" segments, scanning from the end. Returns the new length.
     */
    static int compress(char[] span) {
        int spanLength = span.length;
        for (int i = 0; i < spanLength; i++) {
            if (span[i] == '\\') span[i] = '/';
        }

        // (ValueListBuilder) Each index records at most one removed segment, and the end one more.
        int[] removedStart = new int[spanLength + 1];
        int[] removedLength = new int[spanLength + 1];
        int removed = 0;

        int slashCount = 0;
        int lastSlash = 0;
        int dotCount = 0;
        int removeSegments = 0;

        for (int i = spanLength - 1; i >= 0; i--) {
            char ch = span[i];

            // compress multiple '/' for file URI
            if (ch == '/') {
                ++slashCount;
            } else {
                if (slashCount > 1) {
                    // else preserve repeated slashes
                    lastSlash = i + 1;
                }
                slashCount = 0;
            }

            if (ch == '.') {
                ++dotCount;
                continue;
            } else if (dotCount != 0) {
                boolean skipSegment = dotCount > 2 || ch != '/'; // canonicalizeAsFilePath
                if (!skipSegment) {
                    // (ch == '/' and dotCount <= 2 hold here)
                    if (lastSlash == i + dotCount + 1 // "/..../"
                        || (lastSlash == 0 && i + dotCount + 1 == spanLength)) { // "/..."
                        //  /./ or /.<eos> or /../ or /..<eos>
                        removedStart[removed] = i + 1;
                        removedLength[removed++] = dotCount + (lastSlash == 0 ? 0 : 1);

                        lastSlash = i;
                        if (dotCount == 2) {
                            // Mark next segment for removal and remove this /../ or /..
                            ++removeSegments;
                        }
                        dotCount = 0;
                        continue;
                    }
                }
                // .NET 4.5 no longer removes trailing dots in a path segment x.../  or  x...<eos>
                dotCount = 0;
            }

            // Now we may want to remove a segment because of previous /../
            if (ch == '/') {
                if (removeSegments != 0) {
                    removeSegments--;
                    removedStart[removed] = i + 1;
                    removedLength[removed++] = lastSlash - i;
                }
                lastSlash = i;
            }
        }

        { // canonicalizeAsFilePath
            if (slashCount <= 1) {
                if (removeSegments != 0 && span[0] != '/') {
                    // remove first not rooted segment
                    removedStart[removed] = 0;
                    removedLength[removed++] = lastSlash + 1;
                } else if (dotCount != 0) {
                    // If final string starts with a segment looking like .[...]/ or .[...]<eos>
                    // then we remove this first segment
                    if (lastSlash == dotCount || (lastSlash == 0 && dotCount == spanLength)) {
                        removedStart[removed] = 0;
                        removedLength[removed++] = dotCount + (lastSlash == 0 ? 0 : 1);
                    }
                }
            }
        }

        if (removed == 0) return spanLength;

        // Merge any remaining segments.
        int writeOffset = removedStart[removed - 1];
        int readOffset = writeOffset;
        for (int i = removed - 1; i >= 0; i--) {
            int start = removedStart[i];
            int length = removedLength[i];
            if (readOffset != start) {
                int segmentLength = start - readOffset;
                System.arraycopy(span, readOffset, span, writeOffset, segmentLength);
                writeOffset += segmentLength;
            }
            readOffset = start + length;
        }
        if (readOffset != spanLength) {
            System.arraycopy(span, readOffset, span, writeOffset, spanLength - readOffset);
            writeOffset += spanLength - readOffset;
        }
        return writeOffset;
    }

    // ------------------------------------------------------------------ chars

    /** {@code UriHelper.DecodeHexChars}: two hex digits as a char, or {@code c_DummyChar}. */
    private static char decodeHexChars(int first, int second) {
        int a = hexFromChar(first);
        int b = hexFromChar(second);
        if ((a | b) == 0xFF) return C_DUMMY_CHAR;
        return (char) ((a << 4) | b);
    }

    /** {@code HexConverter.FromChar}: 0..15, or 0xFF. */
    private static int hexFromChar(int c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        return 0xFF;
    }

    /** {@code UriHelper.IsNotSafeForUnescape}. */
    private static boolean isNotSafeForUnescape(char ch) {
        if (ch <= '\u001F' || (ch >= '\u007F' && ch <= '\u009F')) return true;
        return (RFC3986_RESERVED_MARKS + "%\\#").indexOf(ch) >= 0;
    }

    /** {@code UriHelper.Unreserved}. */
    private static boolean isUnreserved(char c) {
        return isAsciiLetterOrDigit(c) || c == '-' || c == '.' || c == '_' || c == '~';
    }

    /** {@code UriHelper.IsLWS}. */
    private static boolean isLWS(char ch) {
        return ch == ' ' || ch == '\n' || ch == '\r' || ch == '\t';
    }

    /** {@code Uri.GetLengthWithoutTrailingSpaces}. */
    private static int lengthWithoutTrailingSpaces(String str, int length, int idx) {
        int local = length;
        while (local > idx && isLWS(str.charAt(local - 1))) --local;
        return local;
    }

    /** The UTF-8 bytes of a non-ASCII scalar, each through {@code PercentEncodeByte}. */
    private static void percentEncodeScalar(int scalar, StringBuilder dest) {
        if (scalar < 0x800) {
            percentEncodeByte(0xC0 | (scalar >> 6), dest);
            percentEncodeByte(0x80 | (scalar & 0x3F), dest);
        } else if (scalar < 0x10000) {
            percentEncodeByte(0xE0 | (scalar >> 12), dest);
            percentEncodeByte(0x80 | ((scalar >> 6) & 0x3F), dest);
            percentEncodeByte(0x80 | (scalar & 0x3F), dest);
        } else {
            percentEncodeByte(0xF0 | (scalar >> 18), dest);
            percentEncodeByte(0x80 | ((scalar >> 12) & 0x3F), dest);
            percentEncodeByte(0x80 | ((scalar >> 6) & 0x3F), dest);
            percentEncodeByte(0x80 | (scalar & 0x3F), dest);
        }
    }

    /** {@code UriHelper.PercentEncodeByte}: upper-case hex. */
    private static void percentEncodeByte(int b, StringBuilder dest) {
        dest.append('%').append("0123456789ABCDEF".charAt((b >> 4) & 0xF)).append("0123456789ABCDEF".charAt(b & 0xF));
    }

    /** A pointer read in .NET: past the end it is the string's terminating NUL. */
    private static char charAt(String s, int index) {
        return index < s.length() ? s.charAt(index) : '\0';
    }

    private static int indexOfQueryOrFragment(String s, int from) {
        for (int i = from; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '?' || c == '#') return i;
        }
        return -1;
    }

    private static boolean isAsciiDigit(int c) {
        return c >= '0' && c <= '9';
    }

    private static boolean isAsciiHexDigit(int c) {
        return hexFromChar(c) != 0xFF;
    }

    private static boolean isAsciiLetterOrDigit(int c) {
        return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
    }

    /** .NET 10's {@code char.IsLetter}, from its own Unicode data: the BMP ranges of categories Lu, Ll, Lt, Lm and Lo. */
    static boolean isDotNetLetter(char c) {
        int low = 0;
        int high = LETTER_RANGES.length() / 2 - 1;
        while (low <= high) {
            int mid = (low + high) >>> 1;
            if (c < LETTER_RANGES.charAt(2 * mid)) {
                high = mid - 1;
            } else if (c > LETTER_RANGES.charAt(2 * mid + 1)) {
                low = mid + 1;
            } else {
                return true;
            }
        }
        return false;
    }

    /** Inclusive [first, last] pairs; the reference file pins them against .NET's {@code char.IsLetter}. */
    static final String LETTER_RANGES =
        "\u0041\u005A\u0061\u007A\u00AA\u00AA\u00B5\u00B5\u00BA\u00BA\u00C0\u00D6\u00D8\u00F6\u00F8\u02C1"
        + "\u02C6\u02D1\u02E0\u02E4\u02EC\u02EC\u02EE\u02EE\u0370\u0374\u0376\u0377\u037A\u037D\u037F\u037F"
        + "\u0386\u0386\u0388\u038A\u038C\u038C\u038E\u03A1\u03A3\u03F5\u03F7\u0481\u048A\u052F\u0531\u0556"
        + "\u0559\u0559\u0560\u0588\u05D0\u05EA\u05EF\u05F2\u0620\u064A\u066E\u066F\u0671\u06D3\u06D5\u06D5"
        + "\u06E5\u06E6\u06EE\u06EF\u06FA\u06FC\u06FF\u06FF\u0710\u0710\u0712\u072F\u074D\u07A5\u07B1\u07B1"
        + "\u07CA\u07EA\u07F4\u07F5\u07FA\u07FA\u0800\u0815\u081A\u081A\u0824\u0824\u0828\u0828\u0840\u0858"
        + "\u0860\u086A\u0870\u0887\u0889\u088E\u08A0\u08C9\u0904\u0939\u093D\u093D\u0950\u0950\u0958\u0961"
        + "\u0971\u0980\u0985\u098C\u098F\u0990\u0993\u09A8\u09AA\u09B0\u09B2\u09B2\u09B6\u09B9\u09BD\u09BD"
        + "\u09CE\u09CE\u09DC\u09DD\u09DF\u09E1\u09F0\u09F1\u09FC\u09FC\u0A05\u0A0A\u0A0F\u0A10\u0A13\u0A28"
        + "\u0A2A\u0A30\u0A32\u0A33\u0A35\u0A36\u0A38\u0A39\u0A59\u0A5C\u0A5E\u0A5E\u0A72\u0A74\u0A85\u0A8D"
        + "\u0A8F\u0A91\u0A93\u0AA8\u0AAA\u0AB0\u0AB2\u0AB3\u0AB5\u0AB9\u0ABD\u0ABD\u0AD0\u0AD0\u0AE0\u0AE1"
        + "\u0AF9\u0AF9\u0B05\u0B0C\u0B0F\u0B10\u0B13\u0B28\u0B2A\u0B30\u0B32\u0B33\u0B35\u0B39\u0B3D\u0B3D"
        + "\u0B5C\u0B5D\u0B5F\u0B61\u0B71\u0B71\u0B83\u0B83\u0B85\u0B8A\u0B8E\u0B90\u0B92\u0B95\u0B99\u0B9A"
        + "\u0B9C\u0B9C\u0B9E\u0B9F\u0BA3\u0BA4\u0BA8\u0BAA\u0BAE\u0BB9\u0BD0\u0BD0\u0C05\u0C0C\u0C0E\u0C10"
        + "\u0C12\u0C28\u0C2A\u0C39\u0C3D\u0C3D\u0C58\u0C5A\u0C5D\u0C5D\u0C60\u0C61\u0C80\u0C80\u0C85\u0C8C"
        + "\u0C8E\u0C90\u0C92\u0CA8\u0CAA\u0CB3\u0CB5\u0CB9\u0CBD\u0CBD\u0CDD\u0CDE\u0CE0\u0CE1\u0CF1\u0CF2"
        + "\u0D04\u0D0C\u0D0E\u0D10\u0D12\u0D3A\u0D3D\u0D3D\u0D4E\u0D4E\u0D54\u0D56\u0D5F\u0D61\u0D7A\u0D7F"
        + "\u0D85\u0D96\u0D9A\u0DB1\u0DB3\u0DBB\u0DBD\u0DBD\u0DC0\u0DC6\u0E01\u0E30\u0E32\u0E33\u0E40\u0E46"
        + "\u0E81\u0E82\u0E84\u0E84\u0E86\u0E8A\u0E8C\u0EA3\u0EA5\u0EA5\u0EA7\u0EB0\u0EB2\u0EB3\u0EBD\u0EBD"
        + "\u0EC0\u0EC4\u0EC6\u0EC6\u0EDC\u0EDF\u0F00\u0F00\u0F40\u0F47\u0F49\u0F6C\u0F88\u0F8C\u1000\u102A"
        + "\u103F\u103F\u1050\u1055\u105A\u105D\u1061\u1061\u1065\u1066\u106E\u1070\u1075\u1081\u108E\u108E"
        + "\u10A0\u10C5\u10C7\u10C7\u10CD\u10CD\u10D0\u10FA\u10FC\u1248\u124A\u124D\u1250\u1256\u1258\u1258"
        + "\u125A\u125D\u1260\u1288\u128A\u128D\u1290\u12B0\u12B2\u12B5\u12B8\u12BE\u12C0\u12C0\u12C2\u12C5"
        + "\u12C8\u12D6\u12D8\u1310\u1312\u1315\u1318\u135A\u1380\u138F\u13A0\u13F5\u13F8\u13FD\u1401\u166C"
        + "\u166F\u167F\u1681\u169A\u16A0\u16EA\u16F1\u16F8\u1700\u1711\u171F\u1731\u1740\u1751\u1760\u176C"
        + "\u176E\u1770\u1780\u17B3\u17D7\u17D7\u17DC\u17DC\u1820\u1878\u1880\u1884\u1887\u18A8\u18AA\u18AA"
        + "\u18B0\u18F5\u1900\u191E\u1950\u196D\u1970\u1974\u1980\u19AB\u19B0\u19C9\u1A00\u1A16\u1A20\u1A54"
        + "\u1AA7\u1AA7\u1B05\u1B33\u1B45\u1B4C\u1B83\u1BA0\u1BAE\u1BAF\u1BBA\u1BE5\u1C00\u1C23\u1C4D\u1C4F"
        + "\u1C5A\u1C7D\u1C80\u1C8A\u1C90\u1CBA\u1CBD\u1CBF\u1CE9\u1CEC\u1CEE\u1CF3\u1CF5\u1CF6\u1CFA\u1CFA"
        + "\u1D00\u1DBF\u1E00\u1F15\u1F18\u1F1D\u1F20\u1F45\u1F48\u1F4D\u1F50\u1F57\u1F59\u1F59\u1F5B\u1F5B"
        + "\u1F5D\u1F5D\u1F5F\u1F7D\u1F80\u1FB4\u1FB6\u1FBC\u1FBE\u1FBE\u1FC2\u1FC4\u1FC6\u1FCC\u1FD0\u1FD3"
        + "\u1FD6\u1FDB\u1FE0\u1FEC\u1FF2\u1FF4\u1FF6\u1FFC\u2071\u2071\u207F\u207F\u2090\u209C\u2102\u2102"
        + "\u2107\u2107\u210A\u2113\u2115\u2115\u2119\u211D\u2124\u2124\u2126\u2126\u2128\u2128\u212A\u212D"
        + "\u212F\u2139\u213C\u213F\u2145\u2149\u214E\u214E\u2183\u2184\u2C00\u2CE4\u2CEB\u2CEE\u2CF2\u2CF3"
        + "\u2D00\u2D25\u2D27\u2D27\u2D2D\u2D2D\u2D30\u2D67\u2D6F\u2D6F\u2D80\u2D96\u2DA0\u2DA6\u2DA8\u2DAE"
        + "\u2DB0\u2DB6\u2DB8\u2DBE\u2DC0\u2DC6\u2DC8\u2DCE\u2DD0\u2DD6\u2DD8\u2DDE\u2E2F\u2E2F\u3005\u3006"
        + "\u3031\u3035\u303B\u303C\u3041\u3096\u309D\u309F\u30A1\u30FA\u30FC\u30FF\u3105\u312F\u3131\u318E"
        + "\u31A0\u31BF\u31F0\u31FF\u3400\u4DBF\u4E00\uA48C\uA4D0\uA4FD\uA500\uA60C\uA610\uA61F\uA62A\uA62B"
        + "\uA640\uA66E\uA67F\uA69D\uA6A0\uA6E5\uA717\uA71F\uA722\uA788\uA78B\uA7CD\uA7D0\uA7D1\uA7D3\uA7D3"
        + "\uA7D5\uA7DC\uA7F2\uA801\uA803\uA805\uA807\uA80A\uA80C\uA822\uA840\uA873\uA882\uA8B3\uA8F2\uA8F7"
        + "\uA8FB\uA8FB\uA8FD\uA8FE\uA90A\uA925\uA930\uA946\uA960\uA97C\uA984\uA9B2\uA9CF\uA9CF\uA9E0\uA9E4"
        + "\uA9E6\uA9EF\uA9FA\uA9FE\uAA00\uAA28\uAA40\uAA42\uAA44\uAA4B\uAA60\uAA76\uAA7A\uAA7A\uAA7E\uAAAF"
        + "\uAAB1\uAAB1\uAAB5\uAAB6\uAAB9\uAABD\uAAC0\uAAC0\uAAC2\uAAC2\uAADB\uAADD\uAAE0\uAAEA\uAAF2\uAAF4"
        + "\uAB01\uAB06\uAB09\uAB0E\uAB11\uAB16\uAB20\uAB26\uAB28\uAB2E\uAB30\uAB5A\uAB5C\uAB69\uAB70\uABE2"
        + "\uAC00\uD7A3\uD7B0\uD7C6\uD7CB\uD7FB\uF900\uFA6D\uFA70\uFAD9\uFB00\uFB06\uFB13\uFB17\uFB1D\uFB1D"
        + "\uFB1F\uFB28\uFB2A\uFB36\uFB38\uFB3C\uFB3E\uFB3E\uFB40\uFB41\uFB43\uFB44\uFB46\uFBB1\uFBD3\uFD3D"
        + "\uFD50\uFD8F\uFD92\uFDC7\uFDF0\uFDFB\uFE70\uFE74\uFE76\uFEFC\uFF21\uFF3A\uFF41\uFF5A\uFF66\uFFBE"
        + "\uFFC2\uFFC7\uFFCA\uFFCF\uFFD2\uFFD7\uFFDA\uFFDC";
}

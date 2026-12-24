// TLS 1.2 memory-BIO shim for Android Auto Protocol.
// Blood's pkg/tls speaks TLS 1.3 only and has no client-certificate auth, while
// AAP carries TLS 1.2 records inside control messages and encrypts each frame
// as its own TLS record. OpenSSL supplies that missing protocol surface.
#include <openssl/bio.h>
#include <openssl/err.h>
#include <openssl/pem.h>
#include <openssl/ssl.h>
#include <openssl/x509.h>
#include <stdint.h>
#include <string.h>

#define AAP_TLS_SLOTS 32

typedef struct {
    SSL_CTX *ctx;
    SSL *ssl;
    BIO *rbio;
    BIO *wbio;
    int used;
    int done;
} AapTls;

static AapTls slots[AAP_TLS_SLOTS];
static int ssl_ready = 0;

static void ensure_ssl(void) {
    if (!ssl_ready) {
        OPENSSL_init_ssl(0, NULL);
        ssl_ready = 1;
    }
}

static int load_pem_identity(SSL_CTX *ctx, const uint8_t *cert, size_t cert_len,
                             const uint8_t *key, size_t key_len) {
    BIO *cbio = BIO_new_mem_buf(cert, (int)cert_len);
    if (!cbio) return -1;
    X509 *leaf = PEM_read_bio_X509(cbio, NULL, NULL, NULL);
    if (!leaf) {
        BIO_free(cbio);
        return -1;
    }
    if (SSL_CTX_use_certificate(ctx, leaf) != 1) {
        X509_free(leaf);
        BIO_free(cbio);
        return -1;
    }
    X509_free(leaf);
    for (;;) {
        X509 *extra = PEM_read_bio_X509(cbio, NULL, NULL, NULL);
        if (!extra) break;
        if (SSL_CTX_add_extra_chain_cert(ctx, extra) != 1) {
            X509_free(extra);
            BIO_free(cbio);
            return -1;
        }
    }
    BIO_free(cbio);

    BIO *kbio = BIO_new_mem_buf(key, (int)key_len);
    if (!kbio) return -1;
    EVP_PKEY *pkey = PEM_read_bio_PrivateKey(kbio, NULL, NULL, NULL);
    BIO_free(kbio);
    if (!pkey) return -1;
    int ok = SSL_CTX_use_PrivateKey(ctx, pkey);
    EVP_PKEY_free(pkey);
    if (ok != 1) return -1;
    if (SSL_CTX_check_private_key(ctx) != 1) return -1;
    return 0;
}

static int drain_wbio(AapTls *t, uint8_t *out, size_t out_cap) {
    int pending = BIO_pending(t->wbio);
    if (pending <= 0) return 0;
    if ((size_t)pending > out_cap) return -1;
    int n = BIO_read(t->wbio, out, pending);
    return n < 0 ? -1 : n;
}

int aap_tls_new(int client, const uint8_t *cert, size_t cert_len,
                const uint8_t *key, size_t key_len) {
    ensure_ssl();
    int id = -1;
    for (int i = 0; i < AAP_TLS_SLOTS; i++) {
        if (!slots[i].used) {
            id = i;
            break;
        }
    }
    if (id < 0) return -1;

    const SSL_METHOD *method = client ? TLS_client_method() : TLS_server_method();
    SSL_CTX *ctx = SSL_CTX_new(method);
    if (!ctx) return -1;
    SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION);
    SSL_CTX_set_max_proto_version(ctx, TLS1_2_VERSION);
    SSL_CTX_set_verify(ctx, SSL_VERIFY_NONE, NULL);
    if (load_pem_identity(ctx, cert, cert_len, key, key_len) != 0) {
        SSL_CTX_free(ctx);
        return -1;
    }

    SSL *ssl = SSL_new(ctx);
    if (!ssl) {
        SSL_CTX_free(ctx);
        return -1;
    }
    BIO *rbio = BIO_new(BIO_s_mem());
    BIO *wbio = BIO_new(BIO_s_mem());
    if (!rbio || !wbio) {
        if (rbio) BIO_free(rbio);
        if (wbio) BIO_free(wbio);
        SSL_free(ssl);
        SSL_CTX_free(ctx);
        return -1;
    }
    SSL_set_bio(ssl, rbio, wbio);
    if (client) SSL_set_connect_state(ssl);
    else SSL_set_accept_state(ssl);

    slots[id].ctx = ctx;
    slots[id].ssl = ssl;
    slots[id].rbio = rbio;
    slots[id].wbio = wbio;
    slots[id].used = 1;
    slots[id].done = 0;
    return id;
}

void aap_tls_free(int id) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return;
    SSL_free(slots[id].ssl);
    SSL_CTX_free(slots[id].ctx);
    memset(&slots[id], 0, sizeof(slots[id]));
}

int aap_tls_done(int id) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return 0;
    return slots[id].done;
}

int aap_tls_handshake(int id, const uint8_t *in, size_t in_len,
                      uint8_t *out, size_t out_cap) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return -1;
    AapTls *t = &slots[id];
    if (in_len > 0) {
        if (BIO_write(t->rbio, in, (int)in_len) <= 0) return -1;
    }
    if (!t->done) {
        int r = SSL_do_handshake(t->ssl);
        if (r == 1) {
            t->done = 1;
        } else {
            int err = SSL_get_error(t->ssl, r);
            if (err != SSL_ERROR_WANT_READ && err != SSL_ERROR_WANT_WRITE) return -1;
        }
    }
    return drain_wbio(t, out, out_cap);
}

int aap_tls_encrypt(int id, const uint8_t *in, size_t in_len,
                    uint8_t *out, size_t out_cap) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used || !slots[id].done) return -1;
    AapTls *t = &slots[id];
    size_t off = 0;
    while (off < in_len) {
        int n = SSL_write(t->ssl, in + off, (int)(in_len - off));
        if (n <= 0) return -1;
        off += (size_t)n;
    }
    return drain_wbio(t, out, out_cap);
}

int aap_tls_decrypt(int id, const uint8_t *in, size_t in_len,
                    uint8_t *out, size_t out_cap) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used || !slots[id].done) return -1;
    AapTls *t = &slots[id];
    if (in_len > 0) {
        if (BIO_write(t->rbio, in, (int)in_len) <= 0) return -1;
    }
    size_t got = 0;
    for (;;) {
        if (got >= out_cap) break;
        int n = SSL_read(t->ssl, out + got, (int)(out_cap - got));
        if (n > 0) {
            got += (size_t)n;
            continue;
        }
        int err = SSL_get_error(t->ssl, n);
        if (err == SSL_ERROR_WANT_READ || err == SSL_ERROR_WANT_WRITE) break;
        if (n == 0) break;
        return -1;
    }
    // Drain any handshake/alert bytes OpenSSL queued while reading.
    uint8_t discard[256];
    while (BIO_pending(t->wbio) > 0) {
        if (BIO_read(t->wbio, discard, (int)sizeof(discard)) <= 0) break;
    }
    return (int)got;
}

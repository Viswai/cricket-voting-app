"""Creates the connection to Redis."""
import redis


def make_redis(settings):
    # decode_responses=True makes Redis return normal strings instead of bytes.
    # The connection is lazy: nothing is sent until the first command.
    return redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )

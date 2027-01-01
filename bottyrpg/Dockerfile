FROM docker.io/gelbpunkt/python:3.12

ARG IS_CUSTOM=false

LABEL maintainer="adrian@travitia.xyz" \
    description="docker image to run latest BottyRPG"

CMD ["python", "-OO", "/bottyrpg/launcher.py"]

RUN mkdir /bottyrpg && \
    adduser -h /bottyrpg -s /bin/false -D -H idle && \
    chown -R idle:idle /bottyrpg && \
    apk add --no-cache libgcc

USER idle
WORKDIR /bottyrpg/

COPY --chown=idle:idle requirements.txt /bottyrpg/
COPY --chown=idle:idle requirements-custom.txt /bottyrpg/

RUN if [ "$IS_CUSTOM" == 'true' ]; then \
        pip install \
            --no-cache-dir \
            -i https://packages.travitia.xyz/root/idle/+simple/ \
            --no-warn-script-location \
            --pre \
            -r requirements-custom.txt; \
    else \
        pip install \
            --no-cache-dir \
            -i https://packages.travitia.xyz/root/idle/+simple/ \
            --no-warn-script-location \
            --pre \
            -r requirements.txt; \
    fi

COPY --chown=idle:idle . /bottyrpg/

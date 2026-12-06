FROM ubuntu:latest
LABEL authors="cmajoros"

ENTRYPOINT ["top", "-b"]
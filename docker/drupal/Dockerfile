# Drupal 11 (image officielle) + Drush + scripts d'installation de la démo
FROM drupal:11-apache

RUN apt-get update \
    && apt-get install -y --no-install-recommends mariadb-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/drupal
RUN composer require drush/drush --no-interaction --no-progress \
    && ln -sf /opt/drupal/vendor/bin/drush /usr/local/bin/drush

# Module maison : copilote éditorial dans le back-office (activé par entrypoint.sh)
COPY modules/ /opt/drupal/web/modules/custom/
COPY setup.php import.php /opt/setup/
COPY entrypoint.sh /usr/local/bin/demo-entrypoint.sh
# sed : retire d'éventuelles fins de ligne Windows (CRLF), qui empêcheraient bash de lancer le script
RUN sed -i 's/\r$//' /usr/local/bin/demo-entrypoint.sh && chmod +x /usr/local/bin/demo-entrypoint.sh

ENTRYPOINT ["/usr/local/bin/demo-entrypoint.sh"]

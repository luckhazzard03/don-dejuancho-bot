import re
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.domain.entities.customer import Customer, CustomerAddress
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.customer_repository import CustomerRepository
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.customer_mapper import CustomerAddressMapper, CustomerMapper
from app.models.customer import Customer as CustomerModel
from app.models.customer import CustomerAddress as CustomerAddressModel


class SQLAlchemyCustomerRepository(CustomerRepository):
    """Persistencia de clientes y direcciones de entrega."""

    def __init__(
        self,
        session: Session,
        customer_mapper: CustomerMapper | None = None,
        address_mapper: CustomerAddressMapper | None = None,
    ) -> None:
        self._session = session
        self._customer_mapper = (
            customer_mapper if customer_mapper is not None else CustomerMapper()
        )
        self._address_mapper = (
            address_mapper if address_mapper is not None else CustomerAddressMapper()
        )

    @staticmethod
    def _validate_pagination(limit: int, offset: int) -> None:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 500
        ):
            raise ValidationError(
                "El limite debe estar entre 1 y 500.",
                field="limit",
            )

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValidationError(
                "El desplazamiento debe ser mayor o igual a cero.",
                field="offset",
            )

    def _customer_statement(self, restaurant_id: UUID):
        return select(CustomerModel).where(
            CustomerModel.restaurant_id == restaurant_id,
        )

    def _address_statement(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ):
        return select(CustomerAddressModel).where(
            CustomerAddressModel.restaurant_id == restaurant_id,
            CustomerAddressModel.customer_id == customer_id,
        )

    def _get_customer_model(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> CustomerModel | None:
        statement = self._customer_statement(
            restaurant_id,
        ).where(
            CustomerModel.id == entity_id,
        )

        return self._session.scalars(statement).one_or_none()

    def _get_address_model(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        address_id: UUID,
    ) -> CustomerAddressModel | None:
        statement = self._address_statement(
            restaurant_id,
            customer_id,
        ).where(
            CustomerAddressModel.id == address_id,
        )

        return self._session.scalars(statement).one_or_none()

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Customer | None:
        model = self._get_customer_model(
            restaurant_id,
            entity_id,
        )

        if model is None:
            return None

        return self._customer_mapper.to_domain(model)

    def get_by_phone(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
    ) -> Customer | None:
        if not isinstance(phone, PhoneNumber):
            raise ValidationError(
                "Numero telefonico invalido.",
                field="phone",
            )

        statement = self._customer_statement(
            restaurant_id,
        ).where(
            CustomerModel.phone == phone.value,
        )

        model = self._session.scalars(statement).one_or_none()

        if model is None:
            return None

        return self._customer_mapper.to_domain(model)

    def add(self, entity: Customer) -> None:
        self._session.add(
            self._customer_mapper.to_model(entity),
        )
        self._session.flush()

    def update(self, entity: Customer) -> None:
        model = self._get_customer_model(
            entity.restaurant_id,
            entity.id,
        )

        if model is None:
            raise NotFoundError("Cliente", entity.id)

        self._customer_mapper.update_model(entity, model)
        self._session.flush()

    def _apply_customer_filters(
        self,
        statement,
        *,
        search: str | None = None,
        active: bool | None = None,
    ):
        if active is not None:
            statement = statement.where(
                CustomerModel.active.is_(active),
            )

        if search:
            search = search.strip()

            if search:
                conditions = [
                    CustomerModel.full_name.icontains(
                        search,
                        autoescape=True,
                    ),
                ]

                normalized_search = re.sub(
                    r"[\\s().+-]",
                    "",
                    search,
                )

                if normalized_search.isdigit():
                    conditions.append(
                        CustomerModel.phone.contains(
                            normalized_search,
                            autoescape=True,
                        )
                    )

                statement = statement.where(
                    or_(*conditions),
                )

        return statement

    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
        search: str | None = None,
        active: bool | None = None,
    ) -> list[Customer]:
        self._validate_pagination(limit, offset)

        effective_active = active

        if effective_active is None and active_only:
            effective_active = True

        statement = self._apply_customer_filters(
            self._customer_statement(restaurant_id),
            search=search,
            active=effective_active,
        )

        statement = (
            statement.order_by(
                CustomerModel.full_name.asc().nulls_last(),
                CustomerModel.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        models = self._session.scalars(statement).all()

        return [self._customer_mapper.to_domain(model) for model in models]

    def count_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        search: str | None = None,
        active: bool | None = None,
    ) -> int:
        statement = select(func.count(CustomerModel.id)).where(
            CustomerModel.restaurant_id == restaurant_id,
        )

        statement = self._apply_customer_filters(
            statement,
            search=search,
            active=active,
        )

        return int(self._session.scalar(statement) or 0)

    def get_address_by_id(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        address_id: UUID,
    ) -> CustomerAddress | None:
        model = self._get_address_model(
            restaurant_id,
            customer_id,
            address_id,
        )

        if model is None:
            return None

        return self._address_mapper.to_domain(model)

    def list_addresses(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        active_only: bool = True,
    ) -> list[CustomerAddress]:
        statement = self._address_statement(
            restaurant_id,
            customer_id,
        )

        if active_only:
            statement = statement.where(
                CustomerAddressModel.active.is_(True),
            )

        statement = statement.order_by(
            CustomerAddressModel.is_default.desc(),
            CustomerAddressModel.label.asc().nulls_last(),
            CustomerAddressModel.id.asc(),
        )

        models = self._session.scalars(statement).all()

        return [self._address_mapper.to_domain(model) for model in models]

    def get_default_address(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> CustomerAddress | None:
        statement = self._address_statement(
            restaurant_id,
            customer_id,
        ).where(
            CustomerAddressModel.is_default.is_(True),
            CustomerAddressModel.active.is_(True),
        )

        model = self._session.scalars(statement).one_or_none()

        if model is None:
            return None

        return self._address_mapper.to_domain(model)

    def add_address(self, address: CustomerAddress) -> None:
        self._session.add(
            self._address_mapper.to_model(address),
        )
        self._session.flush()

    def update_address(self, address: CustomerAddress) -> None:
        model = self._get_address_model(
            address.restaurant_id,
            address.customer_id,
            address.id,
        )

        if model is None:
            raise NotFoundError("Direccion", address.id)

        self._address_mapper.update_model(address, model)
        self._session.flush()

    def clear_default_addresses(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> None:
        self._session.flush()

        statement = (
            update(CustomerAddressModel)
            .where(
                CustomerAddressModel.restaurant_id == restaurant_id,
                CustomerAddressModel.customer_id == customer_id,
                CustomerAddressModel.is_default.is_(True),
            )
            .values(is_default=False)
            .execution_options(synchronize_session="fetch")
        )

        self._session.execute(statement)
        self._session.flush()

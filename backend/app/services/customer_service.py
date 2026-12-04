from uuid import UUID, uuid4

from app.domain.entities.customer import Customer, CustomerAddress
from app.domain.exceptions.not_found import NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import Address, PhoneNumber


class CustomerService:
    """Gestion de clientes del restaurante."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def _ensure_restaurant(self, restaurant_id: UUID) -> None:
        restaurant = self._uow.restaurants.get_by_id(restaurant_id)

        if restaurant is None:
            raise NotFoundError("Restaurante", restaurant_id)

        restaurant.ensure_active()

    def _get_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> Customer:
        customer = self._uow.customers.get_by_id(
            restaurant_id,
            customer_id,
        )

        if customer is None:
            raise NotFoundError("Cliente", customer_id)

        return customer

    def get_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> Customer:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            return self._get_customer(
                restaurant_id,
                customer_id,
            )

    def list_customers(
        self,
        restaurant_id: UUID,
        *,
        search: str | None = None,
        active: bool | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Customer], int]:
        """Consulta clientes con filtros y paginacion."""

        with self._uow:
            self._ensure_restaurant(restaurant_id)

            customers = self._uow.customers.list_by_restaurant(
                restaurant_id,
                active_only=False,
                search=search,
                active=active,
                limit=limit,
                offset=offset,
            )

            total = self._uow.customers.count_by_restaurant(
                restaurant_id,
                search=search,
                active=active,
            )

            return customers, total

    def get_customer_summary(
        self,
        restaurant_id: UUID,
    ) -> dict[str, int]:
        """Consulta indicadores generales de clientes."""

        with self._uow:
            self._ensure_restaurant(restaurant_id)

            total = self._uow.customers.count_by_restaurant(
                restaurant_id,
            )

            active = self._uow.customers.count_by_restaurant(
                restaurant_id,
                active=True,
            )

            inactive = self._uow.customers.count_by_restaurant(
                restaurant_id,
                active=False,
            )

            return {
                "total_customers": total,
                "active_customers": active,
                "inactive_customers": inactive,
            }

    def get_by_phone(
        self,
        restaurant_id: UUID,
        phone: str,
    ) -> Customer | None:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            return self._uow.customers.get_by_phone(
                restaurant_id,
                PhoneNumber(phone),
            )

    def get_or_create(
        self,
        restaurant_id: UUID,
        phone: str,
        full_name: str | None = None,
    ) -> Customer:
        normalized_phone = PhoneNumber(phone)

        with self._uow:
            self._ensure_restaurant(restaurant_id)

            customer = self._uow.customers.get_by_phone(
                restaurant_id,
                normalized_phone,
            )

            if customer is not None:
                customer.ensure_active()
                return customer

            customer = Customer(
                id=uuid4(),
                restaurant_id=restaurant_id,
                phone=normalized_phone,
                full_name=full_name,
            )

            self._uow.customers.add(customer)
            self._uow.commit()

            return customer

    def get_or_create_in_transaction(
        self, restaurant_id: UUID, phone: str, full_name: str | None = None
    ) -> Customer:
        normalized_phone = PhoneNumber(phone)
        self._ensure_restaurant(restaurant_id)
        customer = self._uow.customers.get_by_phone(restaurant_id, normalized_phone)
        if customer is not None:
            customer.ensure_active()
            return customer
        customer = Customer(
            id=uuid4(),
            restaurant_id=restaurant_id,
            phone=normalized_phone,
            full_name=full_name,
        )
        self._uow.customers.add(customer)
        return customer

    def update_name(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        full_name: str,
    ) -> Customer:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            customer = self._get_customer(
                restaurant_id,
                customer_id,
            )

            customer.ensure_active()
            customer.change_name(full_name)

            self._uow.customers.update(customer)
            self._uow.commit()

            return customer

    def list_addresses(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> list[CustomerAddress]:
        with self._uow:
            self._ensure_restaurant(restaurant_id)
            self._get_customer(restaurant_id, customer_id)

            return self._uow.customers.list_addresses(
                restaurant_id,
                customer_id,
                active_only=True,
            )

    def get_default_address(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> CustomerAddress | None:
        with self._uow:
            self._ensure_restaurant(restaurant_id)
            self._get_customer(restaurant_id, customer_id)

            return self._uow.customers.get_default_address(
                restaurant_id,
                customer_id,
            )

    def update_email(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        email: str | None,
    ) -> Customer:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            customer = self._get_customer(
                restaurant_id,
                customer_id,
            )

            customer.ensure_active()
            customer.change_email(email)

            self._uow.customers.update(customer)
            self._uow.commit()

            return customer

    def add_address(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        address: Address,
        *,
        label: str | None = None,
        is_default: bool = False,
    ) -> CustomerAddress:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            customer = self._get_customer(
                restaurant_id,
                customer_id,
            )

            customer.ensure_active()

            new_address = CustomerAddress(
                id=uuid4(),
                restaurant_id=restaurant_id,
                customer_id=customer_id,
                address=address,
                label=label,
                is_default=is_default,
            )

            if is_default:
                self._uow.customers.clear_default_addresses(
                    restaurant_id,
                    customer_id,
                )

            self._uow.customers.add_address(new_address)
            self._uow.commit()

            return new_address

    def _get_address(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        address_id: UUID,
    ) -> CustomerAddress:
        address = self._uow.customers.get_address_by_id(
            restaurant_id,
            customer_id,
            address_id,
        )

        if address is None:
            raise NotFoundError("Direccion", address_id)

        return address

    def set_default_address(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        address_id: UUID,
    ) -> CustomerAddress:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            customer = self._get_customer(
                restaurant_id,
                customer_id,
            )

            customer.ensure_active()

            address = self._get_address(
                restaurant_id,
                customer_id,
                address_id,
            )

            address.ensure_active()

            self._uow.customers.clear_default_addresses(
                restaurant_id,
                customer_id,
            )

            address.set_default()

            self._uow.customers.update_address(address)
            self._uow.commit()

            return address

    def deactivate_address(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        address_id: UUID,
    ) -> CustomerAddress:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            customer = self._get_customer(
                restaurant_id,
                customer_id,
            )

            customer.ensure_active()

            address = self._get_address(
                restaurant_id,
                customer_id,
                address_id,
            )

            address.deactivate()

            self._uow.customers.update_address(address)
            self._uow.commit()

            return address
